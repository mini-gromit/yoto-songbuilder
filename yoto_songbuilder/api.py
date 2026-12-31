"""Public Python API for embedding the audio engine.

This module is the documented, stable surface that host applications such as
Yoto Studio may call. It only wraps existing engine behavior; it does not add
new processing logic. Callers that need file discovery, per-file probing and
classification, output naming, conversion, or projection can import from here
instead of reaching into private helpers in other modules.

Stability: additions are backward compatible. Removing or renaming a name in
``__all__`` or changing the meaning of returned manifest fields requires a
major engine release (see yoto-studio docs/contracts/AUDIO_CONTRACT.md).
"""

from __future__ import annotations

from pathlib import Path

from . import __version__
from .config import (
    AUDIO_EXTENSIONS,
    EXCLUDED_DIR_NAMES,
    INCOMPLETE_SUFFIXES,
    TARGET_BITRATE_BPS,
    TARGET_CHANNELS,
    TARGET_CODEC,
    TARGET_CONTAINER,
    TARGET_SAMPLE_RATE_HZ,
    YOTO_LIMITS,
    YotoLimits,
)
from .converter import (
    ConversionError,
    OutputConflictError,
    ValidationError,
    build_output_filename,
    clean_tag,
    convert_track,
    resolve_metadata,
    sanitize_filename_component,
)
from .discovery import discover_audio, is_incomplete_filename
from .hashing import sha256_file
from .inventory import _evaluate_audio_target, _process_file
from .probe import ProbeError, is_lossless_codec, probe_audio
from .projection import project_entries, projected_size_bytes

PROFILE_ID = "yoto-myo-mp3-224"
PROFILE_DISPLAY_NAME = "Yoto Make Your Own — MP3 224 kbps"


def target_audio() -> dict:
    """Return the default output audio target as a plain dictionary."""
    return {
        "container": TARGET_CONTAINER,
        "codec": TARGET_CODEC,
        "bitrate_bps": TARGET_BITRATE_BPS,
        "bitrate_mode": "cbr",
        "sample_rate_hz": TARGET_SAMPLE_RATE_HZ,
        "channels": TARGET_CHANNELS,
    }


def target_profile(limits: YotoLimits = YOTO_LIMITS) -> dict:
    """Return the default export profile (audio target + planning limits)."""
    return {
        "profile_id": PROFILE_ID,
        "display_name": PROFILE_DISPLAY_NAME,
        "audio": target_audio(),
        "lossy_policy": "passthrough_or_flag",
        "limits": limits.to_dict(),
    }


def classify_probe(probe: dict) -> tuple[str, bool, list[str]]:
    """Classify a probe result as ``(action, requires_review, warnings)``.

    ``action`` is one of ``convert_lossless``, ``passthrough``,
    ``review_lossy_mismatch``.
    """
    return _evaluate_audio_target(probe)


def probe_entry(
    path: Path | str,
    root: Path | str,
    ffprobe: str = "ffprobe",
    probe_timeout: float = 60.0,
) -> dict:
    """Probe and hash one audio file and return an inventory-shaped entry.

    The entry uses the same fields as entries in an inventory manifest
    (``relative_path`` is relative to *root*). Unreadable or empty files come
    back with ``probe_ok: False`` and an ``error`` rather than raising.
    """
    return _process_file(Path(path), Path(root), ffprobe, probe_timeout)


def output_extension_for(entry: dict) -> str:
    """Return the file extension a prepared output will have for *entry*."""
    if entry.get("lossless"):
        return ".mp3"
    return str(entry.get("extension") or ".mp3")


def output_filename(
    order: int, total: int, metadata: dict, extension: str = ".mp3"
) -> str:
    """Return the deterministic flat-layout output filename for one item.

    Use :func:`output_extension_for` with an inventory entry to pick the
    extension (``.mp3`` for converted lossless sources, the original
    extension for passthrough copies).
    """
    return build_output_filename(order, total, metadata, extension)


def available_extensions() -> frozenset[str]:
    """Return the audio extensions considered during discovery."""
    return AUDIO_EXTENSIONS


def excluded_directory_names() -> frozenset[str]:
    """Return directory names that discovery never descends into."""
    return EXCLUDED_DIR_NAMES


def incomplete_suffixes() -> frozenset[str]:
    """Return filename suffixes treated as incomplete downloads."""
    return INCOMPLETE_SUFFIXES


__all__ = [
    "__version__",
    "PROFILE_ID",
    "PROFILE_DISPLAY_NAME",
    "YotoLimits",
    "YOTO_LIMITS",
    "ProbeError",
    "ConversionError",
    "OutputConflictError",
    "ValidationError",
    "target_audio",
    "target_profile",
    "classify_probe",
    "probe_entry",
    "output_extension_for",
    "output_filename",
    "available_extensions",
    "excluded_directory_names",
    "incomplete_suffixes",
    "discover_audio",
    "is_incomplete_filename",
    "sha256_file",
    "probe_audio",
    "is_lossless_codec",
    "project_entries",
    "projected_size_bytes",
    "build_output_filename",
    "sanitize_filename_component",
    "clean_tag",
    "resolve_metadata",
    "convert_track",
]
