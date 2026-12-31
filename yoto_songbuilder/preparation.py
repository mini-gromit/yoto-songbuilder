"""Playlist selection, preflight planning, and preparation orchestration."""

from __future__ import annotations

import csv
import json
import os
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from .config import MB, YOTO_LIMITS, YotoLimits
from .converter import (
    ConversionError,
    OutputConflictError,
    build_output_filename,
    clean_tag,
    convert_track,
    resolve_metadata,
    validate_mp3_output,
    validate_passthrough_output,
)
from .hashing import sha256_file
from .playlist import load_playlist, normalize_playlist_path
from .projection import project_entries

PREPARATION_SCHEMA_VERSION = 1

PREPARATION_CSV_COLUMNS = [
    "order",
    "status",
    "action",
    "flagged",
    "source_relative_path",
    "source_codec",
    "source_bitrate_bps",
    "source_sample_rate_hz",
    "source_channels",
    "output_file",
    "output_codec",
    "output_bitrate_bps",
    "output_sample_rate_hz",
    "output_channels",
    "output_duration_seconds",
    "output_size_bytes",
    "title",
    "artist",
    "album",
    "track",
    "warnings",
    "error",
]

METADATA_OVERRIDE_KEYS = ("title", "artist", "album", "track")


def load_metadata_overrides(path: Path | str) -> dict[str, dict[str, str]]:
    """Load a JSON map of source-relative path -> output-only metadata overrides."""
    with Path(path).open("r", encoding="utf-8-sig") as handle:
        data = json.load(handle)
    if not isinstance(data, dict):
        raise ValueError("Metadata overrides file must contain a JSON object")
    overrides: dict[str, dict[str, str]] = {}
    for raw_path, values in data.items():
        if not isinstance(values, dict):
            raise ValueError(f"Metadata override for {raw_path!r} must be an object")
        unknown = sorted(set(values) - set(METADATA_OVERRIDE_KEYS))
        if unknown:
            raise ValueError(
                f"Metadata override for {raw_path!r} has unsupported key(s): "
                + ", ".join(unknown)
            )
        normalized_path = normalize_playlist_path(str(raw_path))
        if not normalized_path:
            raise ValueError("Metadata override path must not be empty")
        cleaned: dict[str, str] = {}
        for key in METADATA_OVERRIDE_KEYS:
            if key not in values:
                continue
            value = values[key]
            if value is not None and not isinstance(value, (str, int, float)):
                raise ValueError(
                    f"Metadata override {key} for {raw_path!r} must be a string or number"
                )
            cleaned_value = clean_tag(value)
            if cleaned_value:
                cleaned[key] = cleaned_value
        overrides[normalized_path] = cleaned
    return overrides


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _atomic_write(path: Path, write_callback) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            write_callback(handle)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _csv_value(value: object) -> object:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return " | ".join(str(item) for item in value)
    return value


def select_entries(
    manifest: dict,
    playlist: Path | str | None = None,
    track: str | None = None,
    excludes: list[str] | tuple[str, ...] = (),
) -> dict:
    """Resolve playlist/track selection and detect exclusions/duplicates/missing."""
    entries = manifest.get("entries", [])
    lookup = {entry["relative_path"].casefold(): entry for entry in entries}
    missing: list[str] = []

    if track is not None:
        normalized_track = normalize_playlist_path(track)
        entry = lookup.get(normalized_track.casefold())
        if entry is None:
            missing.append(normalized_track)
            selected: list[dict] = []
        else:
            selected = [entry]
        mode = "track"
    elif playlist is not None:
        selected, missing = load_playlist(playlist, entries)
        mode = "playlist"
    else:
        raise ValueError("Either playlist or track selection is required")

    exclude_keys = {
        normalize_playlist_path(value).casefold()
        for value in excludes
        if str(value).strip()
    }
    excluded = [
        entry["relative_path"]
        for entry in selected
        if entry["relative_path"].casefold() in exclude_keys
    ]
    selected = [
        entry
        for entry in selected
        if entry["relative_path"].casefold() not in exclude_keys
    ]

    path_counts = Counter(entry["relative_path"].casefold() for entry in selected)
    duplicate_paths = sorted(
        {
            entry["relative_path"]
            for entry in selected
            if path_counts[entry["relative_path"].casefold()] > 1
        }
    )

    by_hash: dict[str, list[str]] = defaultdict(list)
    for entry in selected:
        if entry.get("sha256"):
            by_hash[entry["sha256"]].append(entry["relative_path"])
    duplicate_content = [
        {"sha256": sha, "paths": sorted(paths)}
        for sha, paths in sorted(by_hash.items())
        if len(paths) > 1
    ]

    known_keys = {entry["relative_path"].casefold() for entry in entries}
    unknown_excludes = sorted(
        {
            normalized
            for value in excludes
            if (normalized := normalize_playlist_path(value))
            and normalized.casefold() not in known_keys
        }
    )

    return {
        "mode": mode,
        "playlist": str(playlist) if playlist is not None else None,
        "track": normalized_track if track is not None else None,
        "selected_entries": selected,
        "selected_paths": [entry["relative_path"] for entry in selected],
        "selected_count": len(selected),
        "missing": missing,
        "excluded": excluded,
        "excludes_requested": list(excludes),
        "unknown_excludes": unknown_excludes,
        "duplicate_paths": duplicate_paths,
        "duplicate_content": duplicate_content,
    }


def _public_selection(selection: dict) -> dict:
    return {key: value for key, value in selection.items() if key != "selected_entries"}


def _output_extension(entry: dict) -> str:
    if entry.get("lossless"):
        return ".mp3"
    if entry.get("action") == "passthrough":
        return ".mp3"
    extension = (entry.get("extension") or Path(entry.get("relative_path", "")).suffix).casefold()
    return extension if extension and extension != "." else ".bin"


def _output_action(entry: dict) -> str:
    if entry.get("lossless"):
        return "convert_lossless"
    if entry.get("action") == "review_lossy_mismatch":
        return "copy_flagged_passthrough"
    return "copy_passthrough"


def _item_from_entry(
    order: int,
    total: int,
    entry: dict,
    metadata_override: dict[str, str] | None = None,
) -> dict:
    metadata = resolve_metadata(entry, metadata_override)
    extension = _output_extension(entry)
    filename = build_output_filename(order, total, metadata, extension)
    return {
        "order": order,
        "status": "planned",
        "action": _output_action(entry),
        "flagged": entry.get("action") == "review_lossy_mismatch",
        "source_relative_path": entry["relative_path"],
        "source_sha256": entry.get("sha256"),
        "source_codec": entry.get("codec"),
        "source_container_format": entry.get("container_format"),
        "source_bitrate_bps": entry.get("bitrate_bps"),
        "source_sample_rate_hz": entry.get("sample_rate_hz"),
        "source_channels": entry.get("channels"),
        "source_duration_seconds": entry.get("duration_seconds"),
        "source_size_bytes": entry.get("size_bytes"),
        "metadata": metadata,
        "metadata_override_applied": bool(metadata_override),
        "output_file": f"audio/{filename}",
        "output_sha256": None,
        "output_size_bytes": None,
        "output_codec": None,
        "output_bitrate_bps": None,
        "output_sample_rate_hz": None,
        "output_channels": None,
        "output_duration_seconds": None,
        "title": metadata.get("title"),
        "artist": metadata.get("artist"),
        "album": metadata.get("album"),
        "track": metadata.get("track"),
        "warnings": list(entry.get("warnings", [])),
        "error": None,
        "validation": {"ok": None, "errors": []},
    }


def _load_existing_preparation(output_dir: Path) -> dict | None:
    manifest_path = output_dir / "preparation.json"
    if not manifest_path.exists():
        return None
    try:
        with manifest_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ConversionError(
            f"Existing preparation manifest is unreadable: {manifest_path}: {exc}"
        ) from exc
    if not isinstance(data, dict) or "items" not in data:
        raise ConversionError(f"Existing preparation manifest is invalid: {manifest_path}")
    return data


def _source_path_for(entry: dict, source_root: Path) -> Path:
    candidate = (source_root / entry["relative_path"]).resolve()
    try:
        candidate.relative_to(source_root)
    except ValueError as exc:
        raise ConversionError(
            f"Source path escapes the source root: {entry['relative_path']}"
        ) from exc
    if "downloading" in {part.casefold() for part in candidate.parts}:
        raise ConversionError(
            f"Refusing to access a downloading path: {entry['relative_path']}"
        )
    return candidate


def plan_preparation(
    manifest: dict,
    selection: dict,
    output_dir: Path | str,
    include_flagged: bool = False,
    force: bool = False,
    ffprobe: str = "ffprobe",
    probe_timeout: float = 60.0,
    limits: YotoLimits = YOTO_LIMITS,
    source_manifest_path: Path | str | None = None,
    metadata_overrides: dict[str, dict[str, str]] | None = None,
    metadata_overrides_path: Path | str | None = None,
) -> dict:
    """Build a non-destructive preflight plan (no files are written)."""
    source_root = Path(manifest["source_root"]).resolve()
    output_root = Path(output_dir).expanduser().resolve()
    errors: list[dict] = []
    warnings: list[str] = []
    normalized_overrides = {
        normalize_playlist_path(str(path)).casefold(): dict(values)
        for path, values in (metadata_overrides or {}).items()
    }
    selected_keys = {
        entry["relative_path"].casefold() for entry in selection.get("selected_entries", [])
    }
    applied_overrides = [
        entry["relative_path"]
        for entry in selection.get("selected_entries", [])
        if entry["relative_path"].casefold() in normalized_overrides
    ]
    unused_overrides = sorted(
        path for path in normalized_overrides if path not in selected_keys
    )

    def add_error(message: str, *, limit: str | None = None, relative_path: str | None = None) -> None:
        errors.append(
            {
                "limit": limit,
                "relative_path": relative_path,
                "message": message,
            }
        )

    if output_root == source_root or source_root in output_root.parents:
        add_error(
            f"Output directory must not be inside the read-only source root: {output_root}"
        )
    if "downloading" in {part.casefold() for part in output_root.parts}:
        add_error(f"Output directory must not be under a downloading directory: {output_root}")

    if selection["missing"]:
        add_error(
            f"{len(selection['missing'])} selected path(s) not found in source inventory: "
            + ", ".join(selection["missing"]),
            limit="missing_tracks",
        )
    if selection["duplicate_paths"]:
        add_error(
            "Duplicate playlist path(s): " + ", ".join(selection["duplicate_paths"]),
            limit="duplicate_paths",
        )
    for group in selection["duplicate_content"]:
        add_error(
            "Duplicate source content selected (same SHA-256): " + ", ".join(group["paths"]),
            limit="duplicate_content",
        )
    if selection["selected_count"] == 0:
        add_error("No tracks selected.", limit="empty_selection")

    selected_entries: list[dict] = selection["selected_entries"]
    projection = project_entries(selected_entries, limits)
    for violation in projection["violations"]:
        add_error(violation["message"], limit=violation["limit"], relative_path=violation.get("relative_path"))

    try:
        existing_manifest = _load_existing_preparation(output_root)
    except ConversionError as exc:
        existing_manifest = None
        add_error(str(exc), limit="existing_manifest")

    existing_items: dict[str, dict] = {}
    if existing_manifest:
        existing_selection = existing_manifest.get("selection") or {}
        existing_paths = existing_selection.get("selected_paths")
        current_paths = selection.get("selected_paths") or []
        if existing_paths is not None and [
            str(path).casefold() for path in existing_paths
        ] != [str(path).casefold() for path in current_paths]:
            add_error(
                "Output directory already contains a prepared collection with a different "
                "track selection or order; use a fresh --output-dir for a different playlist",
                limit="output_dir_selection_mismatch",
            )
        for existing_item in existing_manifest.get("items", []):
            if isinstance(existing_item, dict) and existing_item.get("output_file"):
                existing_items[existing_item["output_file"]] = existing_item

    total = len(selected_entries)
    items: list[dict] = []
    seen_outputs: set[str] = set()
    if unused_overrides:
        warnings.append(
            "Metadata override path(s) not in selected playlist: "
            + ", ".join(unused_overrides)
        )

    for order, entry in enumerate(selected_entries, start=1):
        override = normalized_overrides.get(entry["relative_path"].casefold())
        item = _item_from_entry(order, total, entry, override)
        items.append(item)
        output_key = item["output_file"].casefold()
        if output_key in seen_outputs:
            add_error(
                f"Output filename collision: {item['output_file']}",
                limit="output_collision",
                relative_path=entry["relative_path"],
            )
            item["status"] = "blocked"
            item["error"] = "output filename collision"
            continue
        seen_outputs.add(output_key)

        if not entry.get("probe_ok"):
            message = f"Source failed inventory probe: {entry['relative_path']}"
            add_error(message, limit="probe_failed", relative_path=entry["relative_path"])
            item["status"] = "blocked"
            item["error"] = message
            continue

        if item["flagged"] and not include_flagged:
            message = (
                f"Lossy source requires compatibility review: {entry['relative_path']} "
                "(re-run with --include-flagged to copy unchanged)"
            )
            add_error(message, limit="flagged", relative_path=entry["relative_path"])
            item["status"] = "blocked"
            item["error"] = "requires compatibility review; pass --include-flagged to copy unchanged"
            continue
        if item["flagged"]:
            item["warnings"] = list(item["warnings"]) + [
                "included unchanged with explicit --include-flagged approval"
            ]

        try:
            source_path = _source_path_for(entry, source_root)
        except ConversionError as exc:
            add_error(str(exc), limit="unsafe_source", relative_path=entry["relative_path"])
            item["status"] = "blocked"
            item["error"] = str(exc)
            continue
        if not source_path.is_file():
            message = f"Source file is missing: {entry['relative_path']}"
            add_error(message, limit="missing_source", relative_path=entry["relative_path"])
            item["status"] = "blocked"
            item["error"] = message
            continue

        output_path = output_root / item["output_file"]
        if output_path.exists():
            if force:
                item["status"] = "planned"
                warnings.append(
                    f"Existing output will be overwritten because --force was given: {item['output_file']}"
                )
                continue
            existing_record = existing_items.get(item["output_file"])
            if (
                existing_record
                and existing_record.get("source_sha256") == entry.get("sha256")
                and existing_record.get("output_sha256")
                and existing_path_sha_matches(output_path, existing_record["output_sha256"])
            ):
                if item["action"] == "convert_lossless":
                    validation = validate_mp3_output(
                        output_path,
                        expected_duration=entry.get("duration_seconds"),
                        expected_metadata=item["metadata"],
                        ffprobe=ffprobe,
                        probe_timeout=probe_timeout,
                    )
                else:
                    validation = validate_passthrough_output(
                        output_path,
                        entry,
                        ffprobe=ffprobe,
                        probe_timeout=probe_timeout,
                    )
                if validation["ok"]:
                    probe = validation["probe"] or {}
                    item["status"] = "skip_existing"
                    item["output_sha256"] = existing_record["output_sha256"]
                    item["output_size_bytes"] = output_path.stat().st_size
                    item["output_codec"] = probe.get("codec")
                    item["output_bitrate_bps"] = probe.get("bitrate_bps")
                    item["output_sample_rate_hz"] = probe.get("sample_rate_hz")
                    item["output_channels"] = probe.get("channels")
                    item["output_duration_seconds"] = probe.get("duration_seconds")
                    item["validation"] = {"ok": True, "errors": []}
                    continue
                message = (
                    f"Existing output failed validation and refuses overwrite: "
                    f"{item['output_file']}: " + "; ".join(validation["errors"])
                )
            else:
                message = (
                    f"Output file already exists without a matching preparation record "
                    f"(refusing to overwrite): {item['output_file']}"
                )
            add_error(message, limit="output_conflict", relative_path=entry["relative_path"])
            item["status"] = "blocked"
            item["error"] = message

    return {
        "schema_version": PREPARATION_SCHEMA_VERSION,
        "generated_at": _now_iso(),
        "mode": selection["mode"],
        "source_manifest": str(source_manifest_path) if source_manifest_path else None,
        "source_root": str(source_root),
        "playlist": selection["playlist"],
        "track": selection["track"],
        "output_dir": str(output_root),
        "target_audio": manifest.get("target_audio"),
        "yoto_limits": limits.to_dict(),
        "include_flagged": include_flagged,
        "force": force,
        "metadata_overrides": {
            "path": (
                str(metadata_overrides_path) if metadata_overrides_path is not None else None
            ),
            "applied": applied_overrides,
            "unused": unused_overrides,
        },
        "selection": _public_selection(selection),
        "projection": projection,
        "preflight_errors": errors,
        "warnings": warnings,
        "items": items,
        "summary": _summarize(items, limits),
        "ok": not errors,
    }


def existing_path_sha_matches(path: Path, expected_sha: str) -> bool:
    try:
        return sha256_file(path) == expected_sha
    except OSError:
        return False


def _summarize(items: list[dict], limits: YotoLimits) -> dict:
    completed_statuses = {
        "converted",
        "copied_passthrough",
        "copied_flagged_passthrough",
        "skip_existing",
        "skipped_existing",
    }
    completed = [item for item in items if item.get("status") in completed_statuses]
    failed = [item for item in items if item.get("status") == "failed"]
    pending = [item for item in items if item.get("status") in ("planned", "pending", "blocked")]

    total_bytes = sum(item.get("output_size_bytes") or 0 for item in completed)
    total_duration = sum(item.get("output_duration_seconds") or 0.0 for item in completed)
    output_codec_counts = Counter(
        item.get("output_codec") or "unknown" for item in completed
    )
    source_codec_counts = Counter(
        item.get("source_codec") or "unknown" for item in completed
    )

    violations: list[dict] = []
    if len(items) > limits.max_tracks:
        violations.append(
            {
                "limit": "max_tracks",
                "actual": len(items),
                "allowed": limits.max_tracks,
                "message": f"{len(items)} tracks exceeds limit {limits.max_tracks}",
            }
        )
    if total_bytes > limits.max_total_bytes:
        violations.append(
            {
                "limit": "max_total_bytes",
                "actual": total_bytes,
                "allowed": limits.max_total_bytes,
                "message": (
                    f"Output size {total_bytes / MB:.2f} MB exceeds "
                    f"{limits.max_total_bytes / MB:.0f} MB total limit"
                ),
            }
        )
    if total_duration > limits.max_total_duration_seconds:
        violations.append(
            {
                "limit": "max_total_duration_seconds",
                "actual": total_duration,
                "allowed": limits.max_total_duration_seconds,
                "message": (
                    f"Output duration {total_duration / 3600:.2f} h exceeds "
                    f"{limits.max_total_duration_seconds / 3600:.0f} h total limit"
                ),
            }
        )
    track_violations: list[dict] = []
    for item in completed:
        size = item.get("output_size_bytes") or 0
        duration = item.get("output_duration_seconds") or 0.0
        if size > limits.max_track_size_bytes:
            track_violations.append(
                {
                    "relative_path": item["source_relative_path"],
                    "limit": "max_track_size_bytes",
                    "actual": size,
                    "allowed": limits.max_track_size_bytes,
                    "message": f"{item['source_relative_path']}: size {size / MB:.2f} MB exceeds stream limit",
                }
            )
        if duration > limits.max_track_duration_seconds:
            track_violations.append(
                {
                    "relative_path": item["source_relative_path"],
                    "limit": "max_track_duration_seconds",
                    "actual": duration,
                    "allowed": limits.max_track_duration_seconds,
                    "message": f"{item['source_relative_path']}: duration exceeds 60 minute limit",
                }
            )
    violations.extend(track_violations)

    warnings: list[str] = []
    if total_bytes > limits.soft_total_bytes and completed:
        warnings.append(
            f"Output size {total_bytes / MB:.2f} MB exceeds "
            f"{limits.soft_total_bytes / MB:.0f} MB soft planning ceiling"
        )

    return {
        "track_count": len(items),
        "completed": len(completed),
        "failed": len(failed),
        "skipped_existing": sum(
            1 for item in items if item.get("status") in ("skip_existing", "skipped_existing")
        ),
        "pending": len(pending),
        "total_output_bytes": total_bytes,
        "total_output_mb": round(total_bytes / MB, 3),
        "total_duration_seconds": round(total_duration, 3),
        "total_duration_hours": round(total_duration / 3600, 3),
        "source_codec_counts": dict(sorted(source_codec_counts.items())),
        "output_codec_counts": dict(sorted(output_codec_counts.items())),
        "lossless_converted": sum(1 for item in completed if item.get("action") == "convert_lossless"),
        "lossy_passthrough": sum(1 for item in completed if item.get("action") == "copy_passthrough"),
        "flagged_included": sum(
            1 for item in completed if item.get("action") == "copy_flagged_passthrough"
        ),
        "within_limits": not violations,
        "within_soft_storage_ceiling": total_bytes <= limits.soft_total_bytes,
        "violations": violations,
        "warnings": warnings,
    }


def _write_preparation_manifests(manifest: dict, output_dir: Path) -> tuple[Path, Path]:
    json_path = output_dir / "preparation.json"
    csv_path = output_dir / "preparation.csv"

    def write_json(handle) -> None:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    def write_csv(handle) -> None:
        writer = csv.DictWriter(handle, fieldnames=PREPARATION_CSV_COLUMNS)
        writer.writeheader()
        for item in manifest.get("items", []):
            row = {}
            for column in PREPARATION_CSV_COLUMNS:
                if column in item and column not in ("metadata",):
                    value = item.get(column)
                elif column in ("title", "artist", "album", "track"):
                    value = item.get("metadata", {}).get(column)
                else:
                    value = item.get(column)
                row[column] = _csv_value(value)
            writer.writerow(row)

    _atomic_write(json_path, write_json)
    _atomic_write(csv_path, write_csv)
    return json_path, csv_path


def write_missing_report(
    path: Path | str,
    plan: dict,
    force: bool = False,
) -> Path:
    """Write a JSON report describing selection, missing, excluded, and duplicate paths."""
    target = Path(path).expanduser()
    if target.exists() and not force:
        raise FileExistsError(
            f"Missing-track report already exists: {target}. Use --force to overwrite."
        )
    selection = plan.get("selection") or {}
    payload = {
        "schema_version": 1,
        "generated_at": _now_iso(),
        "mode": selection.get("mode"),
        "playlist": selection.get("playlist"),
        "track": selection.get("track"),
        "source_manifest": plan.get("source_manifest"),
        "selected_paths": selection.get("selected_paths", []),
        "excluded": selection.get("excluded", []),
        "unknown_excludes": selection.get("unknown_excludes", []),
        "missing": selection.get("missing", []),
        "duplicate_paths": selection.get("duplicate_paths", []),
        "duplicate_content": selection.get("duplicate_content", []),
        "preflight_errors": plan.get("preflight_errors", []),
    }

    def write_json(handle) -> None:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    _atomic_write(target, write_json)
    return target


def prepare_collection(
    manifest: dict,
    *,
    playlist: Path | str | None = None,
    track: str | None = None,
    excludes: list[str] | tuple[str, ...] = (),
    output_dir: Path | str,
    include_flagged: bool = False,
    execute: bool = False,
    force: bool = False,
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    conversion_timeout: float = 600.0,
    probe_timeout: float = 60.0,
    limits: YotoLimits = YOTO_LIMITS,
    source_manifest_path: Path | str | None = None,
    metadata_overrides: dict[str, dict[str, str]] | None = None,
    metadata_overrides_path: Path | str | None = None,
) -> dict:
    """Plan or execute preparation for a playlist or single track."""
    selection = select_entries(manifest, playlist=playlist, track=track, excludes=excludes)
    plan = plan_preparation(
        manifest,
        selection,
        output_dir,
        include_flagged=include_flagged,
        force=force,
        ffprobe=ffprobe,
        probe_timeout=probe_timeout,
        limits=limits,
        source_manifest_path=source_manifest_path,
        metadata_overrides=metadata_overrides,
        metadata_overrides_path=metadata_overrides_path,
    )
    plan["executed"] = False
    plan["manifests"] = None
    if not execute:
        return plan
    if not plan["ok"]:
        return plan

    output_root = Path(plan["output_dir"])
    source_root = Path(plan["source_root"])
    entries_by_path = {
        entry["relative_path"]: entry for entry in selection["selected_entries"]
    }
    output_root.mkdir(parents=True, exist_ok=True)
    (output_root / "audio").mkdir(parents=True, exist_ok=True)

    for item in plan["items"]:
        if item["status"] == "skip_existing":
            continue
        item["status"] = "pending"

    plan["generated_at"] = _now_iso()
    plan["ok"] = False
    _write_preparation_manifests(plan, output_root)

    for item in plan["items"]:
        if item["status"] == "skip_existing":
            continue
        entry = entries_by_path[item["source_relative_path"]]
        source_path = _source_path_for(entry, source_root)
        output_path = output_root / item["output_file"]
        item["status"] = "pending"
        try:
            result = convert_track(
                source_path,
                output_path,
                entry,
                item["metadata"],
                ffmpeg=ffmpeg,
                ffprobe=ffprobe,
                overwrite=force,
                conversion_timeout=conversion_timeout,
                probe_timeout=probe_timeout,
            )
        except (ConversionError, OSError) as exc:
            item["status"] = "failed"
            item["error"] = str(exc)
            item["validation"] = {"ok": False, "errors": [str(exc)]}
        else:
            item["status"] = {
                "convert_lossless": "converted",
                "copy_passthrough": "copied_passthrough",
                "copy_flagged_passthrough": "copied_flagged_passthrough",
            }[result["output_action"]]
            item["output_sha256"] = result["output_sha256"]
            item["output_size_bytes"] = result["output_size_bytes"]
            item["output_codec"] = result["output_codec"]
            item["output_bitrate_bps"] = result["output_bitrate_bps"]
            item["output_sample_rate_hz"] = result["output_sample_rate_hz"]
            item["output_channels"] = result["output_channels"]
            item["output_duration_seconds"] = result["output_duration_seconds"]
            item["validation"] = result["validation"]
            item["error"] = None
        plan["summary"] = _summarize(plan["items"], limits)
        _write_preparation_manifests(plan, output_root)

    plan["summary"] = _summarize(plan["items"], limits)
    plan["ok"] = (
        plan["summary"]["failed"] == 0
        and not plan["preflight_errors"]
        and plan["summary"]["within_limits"]
    )
    plan["executed"] = True
    plan["manifests"] = _write_preparation_manifests(plan, output_root)
    return plan
