"""Projected storage, duration, and Yoto limit checks."""

from __future__ import annotations

from .config import MB, TARGET_BITRATE_BPS, YOTO_LIMITS, YotoLimits


def projected_size_bytes(entry: dict) -> int | None:
    """Project future prepared size for one track.

    Lossless sources are estimated at the 224 kbps CBR target; lossy sources
    are preserved as-is (passthrough), so their current file size is used.
    """
    if not entry.get("probe_ok"):
        return None
    if entry.get("lossless"):
        duration = entry.get("duration_seconds")
        if duration is None:
            return None
        return int(round(duration * TARGET_BITRATE_BPS / 8))
    size = entry.get("size_bytes")
    return int(size) if size is not None else None


def project_entries(
    entries: list[dict],
    limits: YotoLimits = YOTO_LIMITS,
) -> dict:
    track_count = len(entries)
    projected_bytes = 0
    duration_total = 0.0
    unresolved_size = 0
    unresolved_duration = 0
    track_violations: list[dict] = []
    warnings: list[str] = []

    for entry in entries:
        relative_path = entry.get("relative_path", "<unknown>")
        size = projected_size_bytes(entry)
        duration = entry.get("duration_seconds")

        if size is None:
            unresolved_size += 1
        else:
            projected_bytes += size
        if duration is None:
            unresolved_duration += 1
        else:
            duration_total += float(duration)

        if size is not None and size > limits.max_track_size_bytes:
            track_violations.append(
                {
                    "relative_path": relative_path,
                    "limit": "max_track_size_bytes",
                    "actual": size,
                    "allowed": limits.max_track_size_bytes,
                    "message": (
                        f"{relative_path}: projected size {size / MB:.2f} MB exceeds "
                        f"{limits.max_track_size_bytes / MB:.0f} MB per-track limit"
                    ),
                }
            )
        if duration is not None and duration > limits.max_track_duration_seconds:
            track_violations.append(
                {
                    "relative_path": relative_path,
                    "limit": "max_track_duration_seconds",
                    "actual": duration,
                    "allowed": limits.max_track_duration_seconds,
                    "message": (
                        f"{relative_path}: duration {duration / 60:.2f} min exceeds "
                        f"{limits.max_track_duration_seconds / 60:.0f} min per-track limit"
                    ),
                }
            )

    total_violations: list[dict] = []
    if track_count > limits.max_tracks:
        total_violations.append(
            {
                "limit": "max_tracks",
                "actual": track_count,
                "allowed": limits.max_tracks,
                "message": (
                    f"Playlist has {track_count} tracks; limit is {limits.max_tracks}"
                ),
            }
        )
    if projected_bytes > limits.max_total_bytes:
        total_violations.append(
            {
                "limit": "max_total_bytes",
                "actual": projected_bytes,
                "allowed": limits.max_total_bytes,
                "message": (
                    f"Projected size {projected_bytes / MB:.2f} MB exceeds "
                    f"{limits.max_total_bytes / MB:.0f} MB total limit"
                ),
            }
        )
    if duration_total > limits.max_total_duration_seconds:
        total_violations.append(
            {
                "limit": "max_total_duration_seconds",
                "actual": duration_total,
                "allowed": limits.max_total_duration_seconds,
                "message": (
                    f"Projected duration {duration_total / 3600:.2f} h exceeds "
                    f"{limits.max_total_duration_seconds / 3600:.0f} h total limit"
                ),
            }
        )

    if projected_bytes > limits.soft_total_bytes:
        warnings.append(
            f"Projected size {projected_bytes / MB:.2f} MB exceeds the "
            f"{limits.soft_total_bytes / MB:.0f} MB soft planning ceiling"
        )
    if track_count > limits.target_track_count:
        warnings.append(
            f"Track count {track_count} exceeds the target of "
            f"{limits.target_track_count} songs (hard limit {limits.max_tracks})"
        )
    if unresolved_size:
        warnings.append(
            f"{unresolved_size} track(s) have no projected size (probe failed or unknown lossless duration)"
        )
    if unresolved_duration:
        warnings.append(f"{unresolved_duration} track(s) have unknown duration")

    violations = total_violations + track_violations
    return {
        "track_count": track_count,
        "projected_size_bytes": projected_bytes,
        "projected_size_mb": round(projected_bytes / MB, 3),
        "projected_duration_seconds": round(duration_total, 3),
        "projected_duration_hours": round(duration_total / 3600, 3),
        "unresolved_size_count": unresolved_size,
        "unresolved_duration_count": unresolved_duration,
        "within_limits": len(violations) == 0,
        "within_soft_storage_ceiling": projected_bytes <= limits.soft_total_bytes,
        "violations": violations,
        "warnings": warnings,
        "limits": limits.to_dict(),
    }
