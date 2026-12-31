"""Single-track audio conversion and validation engine."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from .config import (
    TARGET_BITRATE_BPS,
    TARGET_CHANNELS,
    TARGET_CODEC,
    TARGET_SAMPLE_RATE_HZ,
)
from .hashing import sha256_file
from .probe import ProbeError, probe_audio


class ConversionError(RuntimeError):
    """Raised when a conversion or copy operation fails."""


class ValidationError(ConversionError):
    """Raised when a prepared output fails validation."""

    def __init__(self, message: str, errors: list[str] | None = None):
        super().__init__(message)
        self.errors = errors or [message]


class OutputConflictError(ConversionError):
    """Raised when a target output exists and overwriting was not approved."""


_INVALID_FILENAME_CHARS = re.compile(r'[\x00-\x1f\x7f<>:"/\\|?*]')
_WHITESPACE = re.compile(r"\s+")
_CONTROL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def clean_tag(value: object) -> str | None:
    """Normalize a metadata tag for writing and display."""
    if value is None:
        return None
    text = unicodedata.normalize("NFC", str(value))
    text = _CONTROL_CHARS.sub(" ", text)
    text = _WHITESPACE.sub(" ", text).strip()
    return text or None


def resolve_metadata(
    entry: dict,
    overrides: dict[str, object] | None = None,
) -> dict[str, str | None]:
    """Return cleaned metadata, applying output-only overrides when provided."""
    overrides = overrides or {}
    title = clean_tag(overrides.get("title")) or clean_tag(entry.get("title"))
    if not title:
        stem = Path(entry.get("relative_path") or "track").stem
        title = clean_tag(stem.replace("_", " ")) or "Untitled"
    metadata: dict[str, str | None] = {
        "title": title,
        "artist": clean_tag(overrides.get("artist")) or clean_tag(entry.get("artist")),
        "album": clean_tag(overrides.get("album")) or clean_tag(entry.get("album")),
    }
    track = clean_tag(overrides.get("track")) or clean_tag(entry.get("track"))
    if track:
        metadata["track"] = track
    return metadata


def sanitize_filename_component(text: object, max_length: int = 80) -> str:
    """Return a Windows-safe filename component."""
    value = unicodedata.normalize("NFC", str(text or ""))
    value = _INVALID_FILENAME_CHARS.sub(" ", value)
    value = _WHITESPACE.sub(" ", value).strip()
    value = value.strip(". ")
    if len(value) > max_length:
        value = value[:max_length].rstrip(". ")
    return value


def build_output_filename(
    order: int,
    total: int,
    metadata: dict[str, str | None],
    extension: str = ".mp3",
) -> str:
    """Build a deterministic, numbered, readable output filename."""
    width = max(2, len(str(max(total, 1))))
    title = sanitize_filename_component(metadata.get("title") or "Untitled", 80) or "Untitled"
    artist = sanitize_filename_component(metadata.get("artist") or "", 50)
    parts = [f"{order:0{width}d}", title]
    if artist:
        parts.append(artist)
    filename = " - ".join(parts) + extension.casefold()
    return filename


def validate_mp3_output(
    path: Path | str,
    expected_duration: float | None = None,
    expected_metadata: dict[str, str | None] | None = None,
    ffprobe: str = "ffprobe",
    probe_timeout: float = 60.0,
) -> dict:
    """Validate a converted MP3 against the Yoto target and metadata."""
    errors: list[str] = []
    try:
        probe = probe_audio(path, ffprobe=ffprobe, timeout=probe_timeout)
    except ProbeError as exc:
        return {"ok": False, "errors": [f"FFprobe validation failed: {exc}"], "probe": None}

    if probe["codec"] != TARGET_CODEC:
        errors.append(f"codec is {probe['codec']}, expected {TARGET_CODEC}")
    if probe["bitrate_bps"] != TARGET_BITRATE_BPS:
        errors.append(
            f"bitrate is {probe['bitrate_bps']} bps, expected {TARGET_BITRATE_BPS} bps CBR"
        )
    if probe["sample_rate_hz"] != TARGET_SAMPLE_RATE_HZ:
        errors.append(
            f"sample rate is {probe['sample_rate_hz']} Hz, expected {TARGET_SAMPLE_RATE_HZ} Hz"
        )
    if probe["channels"] != TARGET_CHANNELS:
        errors.append(f"channels is {probe['channels']}, expected {TARGET_CHANNELS}")

    actual_duration = probe.get("duration_seconds")
    if expected_duration is not None:
        if actual_duration is None:
            errors.append("duration could not be read from output")
        else:
            tolerance = max(0.5, abs(expected_duration) * 0.01)
            if abs(actual_duration - expected_duration) > tolerance:
                errors.append(
                    f"duration {actual_duration:.3f}s differs from source "
                    f"{expected_duration:.3f}s by more than {tolerance:.3f}s"
                )

    for key in ("title", "artist", "album", "track"):
        expected = (expected_metadata or {}).get(key)
        if expected:
            actual = probe.get(key)
            if actual != expected:
                errors.append(f"metadata {key} is {actual!r}, expected {expected!r}")

    return {"ok": not errors, "errors": errors, "probe": probe}


def validate_passthrough_output(
    path: Path | str,
    source_entry: dict,
    ffprobe: str = "ffprobe",
    probe_timeout: float = 60.0,
) -> dict:
    """Validate that a copied lossy output is byte-identical and probeable."""
    errors: list[str] = []
    target = Path(path)
    try:
        probe = probe_audio(target, ffprobe=ffprobe, timeout=probe_timeout)
    except ProbeError as exc:
        return {"ok": False, "errors": [f"FFprobe validation failed: {exc}"], "probe": None}

    if source_entry.get("sha256"):
        actual_sha = sha256_file(target)
        if actual_sha != source_entry["sha256"]:
            errors.append("copied output SHA-256 differs from source")
    if source_entry.get("codec") and probe["codec"] != source_entry["codec"]:
        errors.append(
            f"codec is {probe['codec']}, expected source codec {source_entry['codec']}"
        )
    source_duration = source_entry.get("duration_seconds")
    actual_duration = probe.get("duration_seconds")
    if source_duration is not None and actual_duration is not None:
        tolerance = max(0.5, abs(source_duration) * 0.01)
        if abs(actual_duration - source_duration) > tolerance:
            errors.append(
                f"duration {actual_duration:.3f}s differs from source {source_duration:.3f}s"
            )

    return {"ok": not errors, "errors": errors, "probe": probe}


def _run_ffmpeg_convert(
    source_path: Path,
    temp_path: Path,
    metadata: dict[str, str | None],
    ffmpeg: str,
    timeout: float,
) -> None:
    command = [
        ffmpeg,
        "-y",
        "-nostdin",
        "-hide_banner",
        "-xerror",
        "-loglevel",
        "error",
        "-i",
        str(source_path),
        "-vn",
        "-map",
        "0:a:0",
        "-map_metadata",
        "0",
        "-c:a",
        "libmp3lame",
        "-b:a",
        f"{TARGET_BITRATE_BPS // 1000}k",
        "-ar",
        str(TARGET_SAMPLE_RATE_HZ),
        "-ac",
        str(TARGET_CHANNELS),
        "-id3v2_version",
        "3",
    ]
    for key in ("title", "artist", "album", "track"):
        value = metadata.get(key)
        if value:
            command += ["-metadata", f"{key}={value}"]
    command.append(str(temp_path))

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise ConversionError(f"FFmpeg executable not found: {ffmpeg}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ConversionError(f"FFmpeg timed out after {timeout} seconds") from exc
    except OSError as exc:
        raise ConversionError(f"Failed to launch FFmpeg: {exc}") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if len(detail) > 500:
            detail = detail[:500] + "..."
        raise ConversionError(detail or f"FFmpeg exited with code {completed.returncode}")


def _make_temp_path(output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    suffix = output_path.suffix or ".tmp"
    fd, temp_name = tempfile.mkstemp(
        prefix=f".tmp-{output_path.stem[:20]}-", suffix=suffix, dir=str(output_path.parent)
    )
    os.close(fd)
    return Path(temp_name)


def convert_track(
    source_path: Path | str,
    output_path: Path | str,
    entry: dict,
    metadata: dict[str, str | None],
    ffmpeg: str = "ffmpeg",
    ffprobe: str = "ffprobe",
    overwrite: bool = False,
    conversion_timeout: float = 600.0,
    probe_timeout: float = 60.0,
) -> dict:
    """Prepare one track (convert lossless or copy lossy) with validation.

    Writes to a temporary file in the destination directory and promotes it to
    *output_path* only after validation succeeds.
    """
    source = Path(source_path)
    destination = Path(output_path)
    if not source.is_file():
        raise ConversionError(f"Source file does not exist: {source}")
    if source.resolve() == destination.resolve():
        raise ConversionError("Output path must not equal source path")
    if destination.exists() and not overwrite:
        raise OutputConflictError(
            f"Output already exists (refusing to overwrite): {destination}"
        )

    action = entry.get("action")
    if action not in ("convert_lossless", "passthrough", "review_lossy_mismatch"):
        raise ConversionError(f"Entry action is not convertible: {action!r}")
    is_lossless = bool(entry.get("lossless"))

    temp_path = _make_temp_path(destination)
    try:
        if is_lossless:
            _run_ffmpeg_convert(source, temp_path, metadata, ffmpeg, conversion_timeout)
            validation = validate_mp3_output(
                temp_path,
                expected_duration=entry.get("duration_seconds"),
                expected_metadata=metadata,
                ffprobe=ffprobe,
                probe_timeout=probe_timeout,
            )
            output_action = "convert_lossless"
        else:
            shutil.copyfile(source, temp_path)
            validation = validate_passthrough_output(
                temp_path,
                entry,
                ffprobe=ffprobe,
                probe_timeout=probe_timeout,
            )
            output_action = (
                "copy_flagged_passthrough"
                if action == "review_lossy_mismatch"
                else "copy_passthrough"
            )

        if not validation["ok"]:
            raise ValidationError(
                "Prepared output failed validation: " + "; ".join(validation["errors"]),
                validation["errors"],
            )

        if destination.exists() and not overwrite:
            raise OutputConflictError(
                f"Output already exists (refusing to overwrite): {destination}"
            )
        os.replace(temp_path, destination)
        temp_path = None

        probe = validation["probe"] or {}
        return {
            "output_action": output_action,
            "output_path": str(destination),
            "output_sha256": sha256_file(destination),
            "output_size_bytes": destination.stat().st_size,
            "output_codec": probe.get("codec"),
            "output_container_format": probe.get("container_format"),
            "output_bitrate_bps": probe.get("bitrate_bps"),
            "output_sample_rate_hz": probe.get("sample_rate_hz"),
            "output_channels": probe.get("channels"),
            "output_duration_seconds": probe.get("duration_seconds"),
            "output_title": probe.get("title"),
            "output_artist": probe.get("artist"),
            "output_album": probe.get("album"),
            "validation": {"ok": True, "errors": []},
        }
    finally:
        if temp_path is not None:
            try:
                temp_path.unlink()
            except OSError:
                pass
