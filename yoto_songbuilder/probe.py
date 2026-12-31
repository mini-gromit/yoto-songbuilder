"""FFprobe wrapper and codec classification."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .config import LOSSLESS_CODECS


class ProbeError(RuntimeError):
    """Raised when FFprobe cannot read an audio file."""


def is_lossless_codec(codec: str | None) -> bool:
    if not codec:
        return False
    normalized = codec.casefold()
    return normalized in LOSSLESS_CODECS or normalized.startswith("pcm_")


def _to_positive_int(value: object) -> int | None:
    try:
        number = int(float(str(value)))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _to_float(value: object) -> float | None:
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        return None
    return number if number >= 0 else None


def _lookup_tag(tags: dict | None, name: str) -> str | None:
    if not isinstance(tags, dict):
        return None
    wanted = name.casefold()
    for key, value in tags.items():
        if str(key).casefold() == wanted and value is not None:
            text = str(value).strip()
            if text:
                return text
    return None


def probe_audio(
    path: Path | str,
    ffprobe: str = "ffprobe",
    timeout: float = 60.0,
) -> dict:
    """Return normalized audio metadata for *path* using FFprobe."""
    command = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(path),
    ]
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
        raise ProbeError(f"FFprobe executable not found: {ffprobe}") from exc
    except subprocess.TimeoutExpired as exc:
        raise ProbeError(f"FFprobe timed out after {timeout} seconds") from exc
    except OSError as exc:
        raise ProbeError(f"Failed to launch FFprobe: {exc}") from exc

    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "").strip()
        if len(detail) > 500:
            detail = detail[:500] + "..."
        raise ProbeError(detail or f"FFprobe exited with code {completed.returncode}")

    try:
        data = json.loads(completed.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ProbeError(f"Invalid JSON from FFprobe: {exc}") from exc

    streams = data.get("streams") or []
    audio_streams = [
        stream
        for stream in streams
        if isinstance(stream, dict) and stream.get("codec_type") == "audio"
    ]
    if not audio_streams:
        raise ProbeError("No audio stream found")

    stream = audio_streams[0]
    container = data.get("format") or {}

    codec = (stream.get("codec_name") or "").strip().casefold() or None
    if not codec:
        raise ProbeError("Audio stream has no codec_name")

    sample_rate = _to_positive_int(stream.get("sample_rate"))
    channels = _to_positive_int(stream.get("channels"))
    if sample_rate is None or channels is None:
        raise ProbeError("Audio stream has no valid sample rate or channel layout")

    bitrate = _to_positive_int(stream.get("bit_rate"))
    if bitrate is None:
        bitrate = _to_positive_int(container.get("bit_rate"))

    duration = _to_float(container.get("duration"))
    if duration is None:
        duration = _to_float(stream.get("duration"))

    format_tags = container.get("tags") if isinstance(container.get("tags"), dict) else {}
    stream_tags = stream.get("tags") if isinstance(stream.get("tags"), dict) else {}

    metadata = {}
    for key in ("title", "artist", "album", "track"):
        metadata[key] = _lookup_tag(format_tags, key) or _lookup_tag(stream_tags, key)

    return {
        "container_format": container.get("format_name") or None,
        "codec": codec,
        "lossless": is_lossless_codec(codec),
        "bitrate_bps": bitrate,
        "sample_rate_hz": sample_rate,
        "channels": channels,
        "duration_seconds": duration,
        "title": metadata["title"],
        "artist": metadata["artist"],
        "album": metadata["album"],
        "track": metadata["track"],
    }
