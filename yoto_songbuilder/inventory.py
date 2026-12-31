"""Read-only inventory: probe, hash, classify, deduplicate, and report."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import tempfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from .config import (
    EXCLUDED_DIR_NAMES,
    TARGET_BITRATE_BPS,
    TARGET_CHANNELS,
    TARGET_CODEC,
    TARGET_CONTAINER,
    TARGET_SAMPLE_RATE_HZ,
    YOTO_LIMITS,
    YotoLimits,
)
from .discovery import discover_audio
from .probe import ProbeError, probe_audio
from .projection import project_entries

SCHEMA_VERSION = 1

CSV_COLUMNS = [
    "relative_path",
    "filename",
    "extension",
    "size_bytes",
    "sha256",
    "probe_ok",
    "audio_class",
    "codec",
    "container_format",
    "bitrate_bps",
    "sample_rate_hz",
    "channels",
    "duration_seconds",
    "lossless",
    "action",
    "requires_review",
    "is_duplicate",
    "duplicate_of",
    "title",
    "artist",
    "album",
    "warnings",
    "error",
]


def _sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _empty_entry(relative_path: str, filename: str, extension: str) -> dict:
    return {
        "relative_path": relative_path,
        "filename": filename,
        "extension": extension,
        "size_bytes": None,
        "sha256": None,
        "probe_ok": False,
        "error": None,
        "container_format": None,
        "codec": None,
        "lossless": None,
        "audio_class": "unknown",
        "bitrate_bps": None,
        "sample_rate_hz": None,
        "channels": None,
        "duration_seconds": None,
        "title": None,
        "artist": None,
        "album": None,
        "action": "probe_failed",
        "requires_review": True,
        "is_duplicate": False,
        "duplicate_of": None,
        "warnings": [],
    }


def _evaluate_audio_target(probe: dict) -> tuple[str, bool, list[str]]:
    warnings: list[str] = []
    if probe.get("duration_seconds") is None:
        warnings.append("duration could not be determined")

    if probe["lossless"]:
        return "convert_lossless", False, warnings

    mismatches: list[str] = []
    if probe.get("codec") != TARGET_CODEC:
        mismatches.append(f"codec {probe.get('codec')} (target {TARGET_CODEC})")
    if probe.get("bitrate_bps") is None:
        mismatches.append(f"bitrate unknown (target {TARGET_BITRATE_BPS} bps CBR)")
    elif probe.get("bitrate_bps") != TARGET_BITRATE_BPS:
        mismatches.append(
            f"bitrate {probe.get('bitrate_bps')} bps (target {TARGET_BITRATE_BPS} bps CBR)"
        )
    if probe.get("sample_rate_hz") != TARGET_SAMPLE_RATE_HZ:
        mismatches.append(
            f"sample rate {probe.get('sample_rate_hz')} Hz (target {TARGET_SAMPLE_RATE_HZ} Hz)"
        )
    if probe.get("channels") != TARGET_CHANNELS:
        mismatches.append(f"channels {probe.get('channels')} (target {TARGET_CHANNELS})")

    if mismatches:
        warnings.append(
            "lossy source differs from target ("
            + "; ".join(mismatches)
            + "); preserve without re-encoding and review compatibility"
        )
        return "review_lossy_mismatch", True, warnings

    return "passthrough", False, warnings


def _process_file(
    path: Path,
    root: Path,
    ffprobe: str,
    probe_timeout: float,
) -> dict:
    relative_path = path.relative_to(root).as_posix()
    entry = _empty_entry(relative_path, path.name, path.suffix.casefold())
    errors: list[str] = []

    try:
        entry["size_bytes"] = path.stat().st_size
    except OSError as exc:
        errors.append(f"stat failed: {exc}")

    try:
        entry["sha256"] = _sha256_file(path)
    except OSError as exc:
        errors.append(f"hash failed: {exc}")

    if entry["size_bytes"] == 0:
        entry["error"] = "; ".join(errors + ["file is empty (0 bytes)"])
        entry["warnings"] = ["file is empty (0 bytes)"]
        return entry

    try:
        probe = probe_audio(path, ffprobe=ffprobe, timeout=probe_timeout)
    except ProbeError as exc:
        errors.append(f"ffprobe failed: {exc}")
        entry["error"] = "; ".join(errors)
        entry["warnings"] = [f"ffprobe failed: {exc}"]
        return entry

    if entry["size_bytes"] is None:
        entry["error"] = "; ".join(errors) or "file size unavailable"
        entry["warnings"] = ["file could not be read"]
        return entry

    action, requires_review, warnings = _evaluate_audio_target(probe)
    entry.update(
        {
            "probe_ok": True,
            "error": "; ".join(errors) if errors else None,
            "container_format": probe["container_format"],
            "codec": probe["codec"],
            "lossless": probe["lossless"],
            "audio_class": "lossless" if probe["lossless"] else "lossy",
            "bitrate_bps": probe["bitrate_bps"],
            "sample_rate_hz": probe["sample_rate_hz"],
            "channels": probe["channels"],
            "duration_seconds": probe["duration_seconds"],
            "title": probe["title"],
            "artist": probe["artist"],
            "album": probe["album"],
            "action": action,
            "requires_review": requires_review,
            "warnings": warnings,
        }
    )
    return entry


def _mark_duplicates(entries: list[dict]) -> tuple[list[dict], int]:
    by_hash: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        if entry.get("sha256"):
            by_hash[entry["sha256"]].append(entry)

    duplicate_groups: list[dict] = []
    wasted_bytes = 0
    for sha256, group in by_hash.items():
        if len(group) < 2:
            continue
        group.sort(key=lambda item: item["relative_path"].casefold())
        canonical = group[0]
        for entry in group[1:]:
            entry["is_duplicate"] = True
            entry["duplicate_of"] = canonical["relative_path"]
        size = canonical.get("size_bytes") or 0
        wasted = size * (len(group) - 1)
        wasted_bytes += wasted
        duplicate_groups.append(
            {
                "sha256": sha256,
                "size_bytes": size,
                "count": len(group),
                "wasted_bytes": wasted,
                "paths": [item["relative_path"] for item in group],
            }
        )

    duplicate_groups.sort(key=lambda item: item["paths"][0].casefold())
    return duplicate_groups, wasted_bytes


def _find_filename_collisions(entries: list[dict]) -> list[dict]:
    by_name: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        by_name[entry["filename"].casefold()].append(entry)

    collisions: list[dict] = []
    for group in by_name.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda item: item["relative_path"].casefold())
        collisions.append(
            {
                "filename": group[0]["filename"],
                "count": len(group),
                "paths": [item["relative_path"] for item in group],
            }
        )
    collisions.sort(key=lambda item: item["filename"].casefold())
    return collisions


def _build_summary(
    entries: list[dict],
    discovery_stats: dict[str, int],
    duplicate_groups: list[dict],
    duplicate_wasted_bytes: int,
    filename_collisions: list[dict],
) -> dict:
    probe_ok = [entry for entry in entries if entry["probe_ok"]]
    codec_counts = Counter(entry["codec"] or "unknown" for entry in probe_ok)
    format_counts = Counter(entry["container_format"] or "unknown" for entry in probe_ok)
    action_counts = Counter(entry["action"] for entry in entries)
    warning_counts = Counter(
        warning for entry in entries for warning in entry.get("warnings", [])
    )
    total_source_bytes = sum(entry.get("size_bytes") or 0 for entry in entries)
    total_duration = sum(entry.get("duration_seconds") or 0.0 for entry in probe_ok)
    duplicate_extra_files = sum(group["count"] - 1 for group in duplicate_groups)

    return {
        "discovered_audio_files": len(entries),
        "probed_ok": len(probe_ok),
        "probe_failed": len(entries) - len(probe_ok),
        "total_source_bytes": total_source_bytes,
        "total_source_mb": round(total_source_bytes / 1_000_000, 3),
        "total_source_duration_seconds": round(total_duration, 3),
        "total_source_duration_hours": round(total_duration / 3600, 3),
        "lossless_files": sum(1 for entry in probe_ok if entry["lossless"]),
        "lossy_files": sum(1 for entry in probe_ok if entry["lossless"] is False),
        "unique_content_files": len(
            {entry["sha256"] for entry in entries if entry.get("sha256")}
        ),
        "duplicate_group_count": len(duplicate_groups),
        "duplicate_extra_files": duplicate_extra_files,
        "duplicate_wasted_bytes": duplicate_wasted_bytes,
        "filename_collision_count": len(filename_collisions),
        "filename_collisions": filename_collisions,
        "duplicate_groups": duplicate_groups,
        "codec_counts": dict(sorted(codec_counts.items())),
        "format_counts": dict(sorted(format_counts.items())),
        "action_counts": dict(sorted(action_counts.items())),
        "requires_review_count": sum(1 for entry in entries if entry["requires_review"]),
        "warning_counts": dict(sorted(warning_counts.items())),
        "discovery": {
            "skipped_incomplete_files": discovery_stats.get(
                "skipped_incomplete_files", 0
            ),
            "skipped_symlinks": discovery_stats.get("skipped_symlinks", 0),
        },
    }


def build_inventory(
    source_root: Path | str,
    ffprobe: str = "ffprobe",
    workers: int = 4,
    probe_timeout: float = 60.0,
    limits: YotoLimits = YOTO_LIMITS,
) -> dict:
    """Scan *source_root* read-only and return the inventory manifest."""
    root = Path(source_root).resolve()
    files, discovery_stats = discover_audio(root)
    workers = max(1, min(int(workers), len(files) or 1))

    def run(path: Path) -> dict:
        return _process_file(path, root, ffprobe, probe_timeout)

    if workers == 1 or len(files) <= 1:
        entries = [run(path) for path in files]
    else:
        with ThreadPoolExecutor(max_workers=workers) as executor:
            entries = list(executor.map(run, files))

    entries.sort(key=lambda entry: entry["relative_path"].casefold())

    duplicate_groups, duplicate_wasted_bytes = _mark_duplicates(entries)
    filename_collisions = _find_filename_collisions(entries)
    summary = _build_summary(
        entries,
        discovery_stats,
        duplicate_groups,
        duplicate_wasted_bytes,
        filename_collisions,
    )

    unique_entries = [
        entry for entry in entries if entry["probe_ok"] and not entry["is_duplicate"]
    ]
    projection_all_unique = project_entries(unique_entries, limits)

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "source_root": str(root),
        "target_audio": {
            "container": TARGET_CONTAINER,
            "codec": TARGET_CODEC,
            "bitrate_bps": TARGET_BITRATE_BPS,
            "sample_rate_hz": TARGET_SAMPLE_RATE_HZ,
            "channels": TARGET_CHANNELS,
        },
        "yoto_limits": limits.to_dict(),
        "summary": summary,
        "projection_all_unique": projection_all_unique,
        "entries": entries,
        "failures": [
            {
                "relative_path": entry["relative_path"],
                "error": entry["error"],
            }
            for entry in entries
            if not entry["probe_ok"]
        ],
    }


def _csv_value(value: object) -> object:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, list):
        return " | ".join(str(item) for item in value)
    return value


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


def write_manifests(
    manifest: dict,
    manifest_dir: Path | str,
    force: bool = False,
) -> tuple[Path, Path]:
    """Write JSON and CSV manifests atomically. Refuses overwrite unless forced."""
    target_dir = Path(manifest_dir)
    json_path = target_dir / "inventory.json"
    csv_path = target_dir / "inventory.csv"
    existing = [path for path in (json_path, csv_path) if path.exists()]
    if existing and not force:
        names = ", ".join(str(path) for path in existing)
        raise FileExistsError(
            f"Manifest output already exists: {names}. Use --force to overwrite."
        )

    def write_json(handle) -> None:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    def write_csv(handle) -> None:
        writer = csv.DictWriter(handle, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for entry in manifest.get("entries", []):
            row = {column: _csv_value(entry.get(column)) for column in CSV_COLUMNS}
            writer.writerow(row)

    _atomic_write(json_path, write_json)
    _atomic_write(csv_path, write_csv)
    return json_path, csv_path


def load_manifest(path: Path | str) -> dict:
    with Path(path).open("r", encoding="utf-8") as handle:
        data = json.load(handle)
    if not isinstance(data, dict) or "entries" not in data:
        raise ValueError(f"Not a valid inventory manifest: {path}")
    return data
