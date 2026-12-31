"""Command-line interface for Yoto Songbuilder."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .artwork import (
    ArtworkError,
    SUPPORTED_EXTENSIONS,
    artwork_status,
    set_artwork,
    validate_artwork,
)
from .config import (
    DEFAULT_ICON_REFERENCE,
    DEFAULT_MANIFEST_DIR,
    DEFAULT_OUTPUT,
    DEFAULT_SOURCE,
    YOTO_LIMITS,
)
from .converter import ConversionError
from .inventory import build_inventory, load_manifest, write_manifests
from .playlist import load_playlist, normalize_playlist_path
from .preparation import (
    load_metadata_overrides,
    prepare_collection,
    write_missing_report,
)
from .projection import project_entries


def _format_counts(counts: dict[str, int]) -> str:
    if not counts:
        return "(none)"
    return ", ".join(f"{key}={value}" for key, value in counts.items())


def _format_projection_lines(label: str, projection: dict) -> list[str]:
    lines = [
        f"{label}: {projection['track_count']} tracks, "
        f"{projection['projected_duration_hours']:.3f} h, "
        f"{projection['projected_size_mb']:.2f} MB projected",
        f"  Within Yoto limits: {'YES' if projection['within_limits'] else 'NO'}",
        "  Within 475 MB soft ceiling: "
        f"{'YES' if projection['within_soft_storage_ceiling'] else 'NO'}",
    ]
    for violation in projection["violations"]:
        lines.append(f"  VIOLATION: {violation['message']}")
    for warning in projection["warnings"]:
        lines.append(f"  WARNING: {warning}")
    return lines


def format_inventory_report(
    manifest: dict,
    dry_run: bool,
    manifest_paths: tuple[Path, Path] | None = None,
) -> str:
    summary = manifest["summary"]
    lines: list[str] = []
    mode = "dry-run (no manifests written)" if dry_run else "manifests written"
    lines.append(f"Inventory complete [{mode}]")
    lines.append(f"Source (read-only): {manifest['source_root']}")
    lines.append(
        f"Discovered audio files: {summary['discovered_audio_files']} "
        f"(probed ok: {summary['probed_ok']}, failed: {summary['probe_failed']})"
    )
    lines.append(
        f"Total source storage: {summary['total_source_mb']:.2f} MB "
        f"({summary['total_source_bytes']} bytes)"
    )
    lines.append(
        f"Total source duration: {summary['total_source_duration_hours']:.3f} h "
        f"({summary['total_source_duration_seconds']:.1f} s)"
    )
    lines.append(
        f"Classification: lossless={summary['lossless_files']}, "
        f"lossy={summary['lossy_files']}"
    )
    lines.append(f"Codec breakdown: {_format_counts(summary['codec_counts'])}")
    lines.append(f"Format breakdown: {_format_counts(summary['format_counts'])}")
    lines.append(f"Actions: {_format_counts(summary['action_counts'])}")
    lines.append(f"Requires review: {summary['requires_review_count']} file(s)")
    lines.append(
        f"Duplicates: {summary['duplicate_group_count']} group(s), "
        f"{summary['duplicate_extra_files']} extra file(s), "
        f"{summary['duplicate_wasted_bytes']} wasted bytes"
    )
    for group in summary["duplicate_groups"][:10]:
        lines.append(
            f"  DUP [{group['count']}x, {group['size_bytes']} bytes]: "
            + " <=> ".join(group["paths"])
        )
    if len(summary["duplicate_groups"]) > 10:
        lines.append(
            f"  ... {len(summary['duplicate_groups']) - 10} more duplicate group(s) in manifest"
        )

    collisions = summary["filename_collisions"]
    lines.append(f"Filename collisions: {summary['filename_collision_count']}")
    for collision in collisions[:10]:
        lines.append(
            f"  COLLISION [{collision['filename']}]: " + " | ".join(collision["paths"])
        )
    if len(collisions) > 10:
        lines.append(f"  ... {len(collisions) - 10} more collision(s) in manifest")

    warnings = summary["warning_counts"]
    lines.append(f"Yoto compatibility warnings: {len(warnings)} variant(s)")
    for message, count in list(warnings.items())[:15]:
        lines.append(f"  [{count}] {message}")
    if len(warnings) > 15:
        lines.append(f"  ... {len(warnings) - 15} more warning variant(s) in manifest")

    if manifest.get("failures"):
        lines.append(f"Failed probes: {len(manifest['failures'])}")
        for failure in manifest["failures"][:10]:
            lines.append(f"  FAIL {failure['relative_path']}: {failure['error']}")
        if len(manifest["failures"]) > 10:
            lines.append(f"  ... {len(manifest['failures']) - 10} more failure(s) in manifest")

    lines.extend(
        _format_projection_lines("Unique collection projection", manifest["projection_all_unique"])
    )

    if manifest_paths:
        lines.append(f"JSON manifest: {manifest_paths[0]}")
        lines.append(f"CSV manifest: {manifest_paths[1]}")
    return "\n".join(lines)


def _cmd_inventory(args: argparse.Namespace) -> int:
    if args.force and not args.write_manifests:
        print("Error: --force requires --write-manifests", file=sys.stderr)
        return 2
    try:
        manifest = build_inventory(
            source_root=args.source,
            ffprobe=args.ffprobe,
            workers=args.workers,
            probe_timeout=args.probe_timeout,
        )
        manifest_paths = None
        if args.write_manifests:
            manifest_paths = write_manifests(
                manifest,
                args.manifest_dir,
                force=args.force,
            )
    except (FileExistsError, FileNotFoundError, NotADirectoryError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    dry_run = not args.write_manifests
    print(format_inventory_report(manifest, dry_run, manifest_paths))
    return 0


def _cmd_project(args: argparse.Namespace) -> int:
    try:
        manifest = load_manifest(args.manifest)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    entries = manifest["entries"]
    if args.playlist:
        try:
            selected, missing = load_playlist(args.playlist, entries)
        except OSError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if missing:
            print(
                f"Error: {len(missing)} playlist path(s) not found in manifest:",
                file=sys.stderr,
            )
            for path in missing:
                print(f"  {path}", file=sys.stderr)
            return 2
        exclude_keys = {
            normalize_playlist_path(value).casefold()
            for value in (args.exclude or [])
            if str(value).strip()
        }
        selected = [
            entry for entry in selected if entry["relative_path"].casefold() not in exclude_keys
        ]
        label = "Playlist projection"
    else:
        selected = [
            entry
            for entry in entries
            if entry.get("probe_ok") and not entry.get("is_duplicate")
        ]
        label = "Unique collection projection"

    projection = project_entries(selected, YOTO_LIMITS)
    if args.json:
        print(
            json.dumps(
                {
                    "selection": label,
                    "playlist": args.playlist,
                    "excluded": list(args.exclude or []),
                    "projection": projection,
                },
                indent=2,
            )
        )
    else:
        print("\n".join(_format_projection_lines(label, projection)))
    return 0


def format_preparation_report(plan: dict) -> str:
    selection = plan["selection"]
    lines: list[str] = []
    if plan.get("executed"):
        mode = "executed"
    else:
        mode = "dry-run (no files written)"
    heading = "Pilot preparation" if plan["mode"] == "track" else "Playlist preparation"
    lines.append(f"{heading} [{mode}]")
    lines.append(f"Source manifest: {plan.get('source_manifest') or '(not recorded)'}")
    lines.append(f"Output directory: {plan['output_dir']}")
    lines.append(
        f"Selected tracks: {selection['selected_count']} "
        f"(mode={plan['mode']}, include_flagged={plan['include_flagged']})"
    )
    if plan.get("playlist"):
        lines.append(f"Playlist: {plan['playlist']}")
    if plan.get("track"):
        lines.append(f"Track: {plan['track']}")
    if selection.get("excluded"):
        lines.append("Excluded: " + ", ".join(selection["excluded"]))
    if selection.get("excludes_requested"):
        if selection.get("unknown_excludes"):
            lines.append(
                "Exclusion paths not in inventory (ignored): "
                + ", ".join(selection["unknown_excludes"])
            )
    if selection.get("missing"):
        lines.append(
            f"Missing tracks (not found in source inventory): {len(selection['missing'])}"
        )
        for path in selection["missing"]:
            lines.append(f"  MISSING {path}")
    if selection.get("duplicate_paths"):
        lines.append("Duplicate playlist paths: " + ", ".join(selection["duplicate_paths"]))
    for group in selection.get("duplicate_content", []):
        lines.append("Duplicate source content: " + " <=> ".join(group["paths"]))

    overrides = plan.get("metadata_overrides") or {}
    if overrides.get("applied"):
        lines.append(
            "Metadata overrides applied: " + ", ".join(overrides["applied"])
        )
    if overrides.get("unused"):
        lines.append(
            "Metadata overrides not in playlist: " + ", ".join(overrides["unused"])
        )

    lines.extend(_format_projection_lines("Selected playlist projection", plan["projection"]))

    for item in plan["items"]:
        marker = " [FLAGGED]" if item.get("flagged") else ""
        line = (
            f"  {item['order']:02d}. [{item['status']}] {item['action']} "
            f"{item['source_relative_path']} -> {item['output_file']}{marker}"
        )
        if item.get("error"):
            line += f" -- {item['error']}"
        lines.append(line)
        if item["status"] == "skip_existing":
            lines.append("      existing validated output matches source; skipping")
    if plan.get("warnings"):
        for warning in plan["warnings"]:
            lines.append(f"WARNING: {warning}")
    if plan.get("preflight_errors"):
        lines.append(f"Preflight errors: {len(plan['preflight_errors'])}")
        for error in plan["preflight_errors"]:
            lines.append(f"  ERROR: {error['message']}")

    summary = plan.get("summary") or {}
    if plan.get("executed") or any(
        item["status"] not in ("planned", "blocked") for item in plan["items"]
    ):
        lines.append(
            "Execution summary: "
            f"completed={summary.get('completed', 0)}, "
            f"failed={summary.get('failed', 0)}, "
            f"skipped_existing={summary.get('skipped_existing', 0)}, "
            f"output={summary.get('total_output_mb', 0):.2f} MB, "
            f"duration={summary.get('total_duration_hours', 0):.3f} h"
        )
        lines.append(
            f"Output codecs: {_format_counts(summary.get('output_codec_counts', {}))}; "
            f"source codecs: {_format_counts(summary.get('source_codec_counts', {}))}"
        )
        lines.append(
            f"Within Yoto limits: {'YES' if summary.get('within_limits') else 'NO'}"
        )
        for violation in summary.get("violations", []):
            lines.append(f"  VIOLATION: {violation['message']}")
        for warning in summary.get("warnings", []):
            lines.append(f"  WARNING: {warning}")
    if plan.get("manifests"):
        lines.append(f"JSON manifest: {plan['manifests'][0]}")
        lines.append(f"CSV manifest: {plan['manifests'][1]}")
    return "\n".join(lines)


def _cmd_prepare(args: argparse.Namespace) -> int:
    try:
        manifest = load_manifest(args.manifest)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.output_dir:
        output_dir = Path(args.output_dir)
    elif args.track is not None:
        output_dir = DEFAULT_OUTPUT / "pilot"
    else:
        output_dir = DEFAULT_OUTPUT / "prepared"
    metadata_overrides = None
    if args.metadata_overrides:
        try:
            metadata_overrides = load_metadata_overrides(args.metadata_overrides)
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"Error: invalid metadata overrides file: {exc}", file=sys.stderr)
            return 2
    try:
        plan = prepare_collection(
            manifest,
            playlist=args.playlist,
            track=args.track,
            excludes=args.exclude or [],
            output_dir=output_dir,
            include_flagged=args.include_flagged,
            execute=args.execute,
            force=args.force,
            ffmpeg=args.ffmpeg,
            ffprobe=args.ffprobe,
            conversion_timeout=args.conversion_timeout,
            probe_timeout=args.probe_timeout,
            source_manifest_path=args.manifest,
            metadata_overrides=metadata_overrides,
            metadata_overrides_path=args.metadata_overrides,
        )
    except (ConversionError, OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(format_preparation_report(plan))
    if args.missing_report:
        try:
            report_path = write_missing_report(
                args.missing_report, plan, force=args.force
            )
        except (FileExistsError, OSError) as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        print(f"Missing-track report: {report_path}")
    if plan.get("preflight_errors") or not plan.get("ok"):
        return 2
    return 0


def _cmd_artwork_validate(args: argparse.Namespace) -> int:
    validation = validate_artwork(args.image)
    if args.json:
        print(json.dumps(validation, indent=2))
    else:
        print(
            f"Artwork: {validation['path']} "
            f"({validation.get('format') or 'unknown'}, "
            f"{validation.get('width')}x{validation.get('height')})"
        )
        print(f"Valid: {'YES' if validation['ok'] else 'NO'}")
        for error in validation["errors"]:
            print(f"  ERROR: {error}")
        for warning in validation["warnings"]:
            print(f"  WARNING: {warning}")
    return 0 if validation["ok"] else 1


def _reference_icons(reference_dir: Path) -> list[dict]:
    if not reference_dir.is_dir():
        raise FileNotFoundError(f"Icon reference directory does not exist: {reference_dir}")
    results = []
    for path in sorted(reference_dir.rglob("*")):
        if path.is_file() and path.suffix.casefold() in SUPPORTED_EXTENSIONS:
            validation = validate_artwork(path)
            results.append(
                {
                    "file": str(path),
                    "name": path.name,
                    "validation": validation,
                }
            )
    return results


def _cmd_artwork_reference(args: argparse.Namespace) -> int:
    reference_dir = Path(args.reference_dir).expanduser()
    try:
        icons = _reference_icons(reference_dir)
    except OSError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps({"reference_dir": str(reference_dir), "icons": icons}, indent=2))
    else:
        print(f"Reference icons (read-only): {reference_dir}")
        print(f"Found {len(icons)} supported image(s)")
        for icon in icons:
            validation = icon["validation"]
            warnings = "; ".join(validation["warnings"])
            print(
                f"  {icon['name']}: {validation.get('format')} "
                f"{validation.get('width')}x{validation.get('height')} "
                f"transparent={validation.get('has_transparency')} "
                f"valid={'YES' if validation['ok'] else 'NO'}"
                + (f" | warnings: {warnings}" if warnings else "")
            )
    return 0


def _resolve_artwork_image(image_value: str, reference_dir: Path) -> Path:
    image = Path(image_value).expanduser()
    if image.exists() or image.is_absolute():
        return image
    candidate = reference_dir / image
    if candidate.exists():
        return candidate
    return image


def _cmd_artwork_set(args: argparse.Namespace) -> int:
    prepared_dir = Path(args.prepared_dir) if args.prepared_dir else DEFAULT_OUTPUT / "prepared"
    reference_dir = Path(args.reference_dir).expanduser()
    image = _resolve_artwork_image(args.image, reference_dir)
    try:
        entry = set_artwork(
            prepared_dir,
            image,
            playlist=args.playlist,
            track=args.track,
            source=args.source,
            license=args.license,
            force=args.force,
        )
    except (ArtworkError, FileExistsError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    validation = entry["validation"]
    print(
        f"Artwork associated: {entry['target_id']} -> {entry['artwork_file']} "
        f"(source={entry['source']}, license={entry['license']})"
    )
    if validation.get("warnings"):
        for warning in validation["warnings"]:
            print(f"  WARNING: {warning}")
    return 0


def _cmd_artwork_status(args: argparse.Namespace) -> int:
    prepared_dir = Path(args.prepared_dir) if args.prepared_dir else DEFAULT_OUTPUT / "prepared"
    try:
        status = artwork_status(prepared_dir)
    except (ArtworkError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(status, indent=2))
    else:
        print(f"Prepared collection: {status['prepared_dir']}")
        print(
            f"Artwork associated: {status['associated_count']}/{status['required']} "
            f"(complete={'YES' if status['complete'] else 'NO'})"
        )
        for record in status["records"]:
            label = record["title"] or record["target_id"]
            order = f"{record['track_order']:02d}." if record["track_order"] else "-"
            line = f"  {order} [{record['state']}] {label}"
            if record.get("artwork_file"):
                line += f" -> {record['artwork_file']}"
            print(line)
            for warning in record.get("warnings", []):
                print(f"      WARNING: {warning}")
            for error in record.get("errors", []):
                print(f"      ERROR: {error}")
    return 0 if status["complete"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yoto-songbuilder",
        description="Read-only inventory, preparation, artwork, and Yoto MYO planning toolkit.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    inventory = subparsers.add_parser(
        "inventory",
        help="Discover and inspect audio files without modifying the source.",
    )
    inventory.add_argument(
        "--source",
        default=str(DEFAULT_SOURCE),
        help="Read-only source directory (default: %(default)s)",
    )
    inventory.add_argument(
        "--manifest-dir",
        default=str(DEFAULT_MANIFEST_DIR),
        help="Directory for inventory.json and inventory.csv (default: %(default)s)",
    )
    inventory.add_argument(
        "--ffprobe",
        default="ffprobe",
        help="Path to ffprobe executable (default: %(default)s)",
    )
    inventory.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Parallel probe workers (default: %(default)s)",
    )
    inventory.add_argument(
        "--probe-timeout",
        type=float,
        default=60.0,
        help="FFprobe timeout in seconds per file (default: %(default)s)",
    )
    mode = inventory.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Report results without writing manifests (default)",
    )
    mode.add_argument(
        "--write-manifests",
        action="store_true",
        help="Write inventory.json and inventory.csv to --manifest-dir",
    )
    inventory.add_argument(
        "--force",
        action="store_true",
        help="Allow overwriting existing manifests (requires --write-manifests)",
    )
    inventory.set_defaults(func=_cmd_inventory)

    project = subparsers.add_parser(
        "project",
        help="Project storage/duration against Yoto limits from a saved inventory.",
    )
    project.add_argument(
        "--manifest",
        default=str(DEFAULT_MANIFEST_DIR / "inventory.json"),
        help="Inventory JSON manifest (default: %(default)s)",
    )
    project.add_argument(
        "--playlist",
        help="Optional text file of source-relative paths (one per line, # comments allowed)",
    )
    project.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Source-relative path to exclude (repeatable)",
    )
    project.add_argument(
        "--json",
        action="store_true",
        help="Emit machine-readable JSON",
    )
    project.set_defaults(func=_cmd_project)

    prepare = subparsers.add_parser(
        "prepare",
        help="Plan or execute conversion/passthrough preparation for a playlist or one track.",
    )
    selection = prepare.add_mutually_exclusive_group(required=True)
    selection.add_argument(
        "--playlist",
        help="Text file of source-relative paths in order (one per line, # comments allowed)",
    )
    selection.add_argument(
        "--track",
        help="Single source-relative path (pilot mode)",
    )
    prepare.add_argument(
        "--manifest",
        default=str(DEFAULT_MANIFEST_DIR / "inventory.json"),
        help="Inventory JSON manifest (default: %(default)s)",
    )
    prepare.add_argument(
        "--output-dir",
        default=None,
        help="Output directory (default: output\\pilot for --track, output\\prepared for --playlist)",
    )
    prepare.add_argument(
        "--exclude",
        action="append",
        default=[],
        help="Source-relative path to exclude from the playlist (repeatable)",
    )
    prepare.add_argument(
        "--include-flagged",
        action="store_true",
        help="Allow flagged lossy tracks to be copied unchanged (passthrough, no re-encoding)",
    )
    execute_mode = prepare.add_mutually_exclusive_group()
    execute_mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Plan only; write nothing (default)",
    )
    execute_mode.add_argument(
        "--execute",
        action="store_true",
        help="Actually prepare audio files and write manifests",
    )
    prepare.add_argument(
        "--force",
        action="store_true",
        help="Allow replacing existing output files/manifests in the output directory",
    )
    prepare.add_argument(
        "--missing-report",
        default=None,
        help="Optional path for a JSON missing-track/selection report",
    )
    prepare.add_argument(
        "--metadata-overrides",
        default=None,
        help="Optional JSON file mapping source-relative paths to output-only metadata overrides",
    )
    prepare.add_argument(
        "--ffmpeg",
        default="ffmpeg",
        help="Path to ffmpeg executable (default: %(default)s)",
    )
    prepare.add_argument(
        "--ffprobe",
        default="ffprobe",
        help="Path to ffprobe executable (default: %(default)s)",
    )
    prepare.add_argument(
        "--conversion-timeout",
        type=float,
        default=600.0,
        help="FFmpeg timeout in seconds per track (default: %(default)s)",
    )
    prepare.add_argument(
        "--probe-timeout",
        type=float,
        default=60.0,
        help="FFprobe timeout in seconds per file (default: %(default)s)",
    )
    prepare.set_defaults(func=_cmd_prepare)

    artwork = subparsers.add_parser(
        "artwork",
        help="Validate and associate 16x16 Yoto artwork with a prepared collection.",
    )
    artwork_sub = artwork.add_subparsers(dest="artwork_command", required=True)

    validate = artwork_sub.add_parser("validate", help="Validate one artwork image.")
    validate.add_argument("image")
    validate.add_argument("--json", action="store_true")
    validate.set_defaults(func=_cmd_artwork_validate)

    reference = artwork_sub.add_parser(
        "reference",
        help="Read-only inspection of the icon reference directory.",
    )
    reference.add_argument(
        "--reference-dir",
        default=str(DEFAULT_ICON_REFERENCE),
        help="Read-only icon reference directory (default: %(default)s)",
    )
    reference.add_argument("--json", action="store_true")
    reference.set_defaults(func=_cmd_artwork_reference)

    set_cmd = artwork_sub.add_parser(
        "set",
        help="Copy validated user-provided artwork into a prepared collection and record it.",
    )
    target = set_cmd.add_mutually_exclusive_group(required=True)
    target.add_argument("--playlist", action="store_true", help="Associate playlist artwork")
    target.add_argument(
        "--track",
        help="Track order number (1-based) or source-relative path in the prepared playlist",
    )
    set_cmd.add_argument("--image", required=True, help="Artwork image path or filename in reference dir")
    set_cmd.add_argument(
        "--prepared-dir",
        default=str(DEFAULT_OUTPUT / "prepared"),
        help="Prepared collection directory (default: %(default)s)",
    )
    set_cmd.add_argument(
        "--reference-dir",
        default=str(DEFAULT_ICON_REFERENCE),
        help="Read-only icon reference directory used for bare filenames (default: %(default)s)",
    )
    set_cmd.add_argument("--source", default="user-provided", help="Artwork source note")
    set_cmd.add_argument("--license", default="unspecified", help="Artwork license note")
    set_cmd.add_argument("--force", action="store_true", help="Replace an existing association")
    set_cmd.set_defaults(func=_cmd_artwork_set)

    status = artwork_sub.add_parser(
        "status",
        help="Report artwork coverage for a prepared collection.",
    )
    status.add_argument(
        "--prepared-dir",
        default=str(DEFAULT_OUTPUT / "prepared"),
        help="Prepared collection directory (default: %(default)s)",
    )
    status.add_argument("--json", action="store_true")
    status.set_defaults(func=_cmd_artwork_status)

    return parser


def _configure_stdio() -> None:
    """Avoid Windows console encoding crashes on non-cp1252 metadata/paths."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass


def main(argv: list[str] | None = None) -> int:
    _configure_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
