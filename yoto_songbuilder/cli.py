"""Command-line interface for Yoto Songbuilder."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .config import DEFAULT_MANIFEST_DIR, DEFAULT_SOURCE, YOTO_LIMITS
from .inventory import build_inventory, load_manifest, write_manifests
from .playlist import load_playlist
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
    lines.append(
        f"Requires review: {summary['requires_review_count']} file(s)"
    )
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

    lines.extend(_format_projection_lines("Unique collection projection", manifest["projection_all_unique"]))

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
                    "projection": projection,
                },
                indent=2,
            )
        )
    else:
        print("\n".join(_format_projection_lines(label, projection)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="yoto-songbuilder",
        description="Read-only music inventory and Yoto MYO planning toolkit.",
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
        "--json",
        action="store_true",
        help="Emit machine-readable JSON",
    )
    project.set_defaults(func=_cmd_project)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
