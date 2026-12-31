"""Read-only recursive discovery of candidate audio files."""

from __future__ import annotations

import os
from pathlib import Path

from .config import AUDIO_EXTENSIONS, EXCLUDED_DIR_NAMES, INCOMPLETE_SUFFIXES


def is_incomplete_filename(filename: str) -> bool:
    return Path(filename).suffix.casefold() in INCOMPLETE_SUFFIXES


def discover_audio(source_root: Path | str) -> tuple[list[Path], dict[str, int]]:
    """Return sorted candidate audio files under *source_root*.

    The walk is read-only, does not follow symlinks, skips excluded directory
    names (such as ``downloading``), and skips incomplete download suffixes.
    """
    root = Path(source_root).expanduser()
    try:
        root = root.resolve(strict=True)
    except FileNotFoundError as exc:
        raise FileNotFoundError(f"Source directory does not exist: {root}") from exc
    if not root.is_dir():
        raise NotADirectoryError(f"Source path is not a directory: {root}")
    if any(part.casefold() in EXCLUDED_DIR_NAMES for part in root.parts):
        raise ValueError(f"Refusing to scan an excluded directory: {root}")

    files: list[Path] = []
    stats = {"skipped_incomplete_files": 0, "skipped_symlinks": 0}

    for dirpath, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current = Path(dirpath)
        kept_dirs: list[str] = []
        for dirname in sorted(dirnames):
            candidate = current / dirname
            if dirname.casefold() in EXCLUDED_DIR_NAMES:
                continue
            if candidate.is_symlink():
                stats["skipped_symlinks"] += 1
                continue
            kept_dirs.append(dirname)
        dirnames[:] = kept_dirs

        for filename in sorted(filenames):
            path = current / filename
            if path.is_symlink():
                stats["skipped_symlinks"] += 1
                continue
            if is_incomplete_filename(filename):
                stats["skipped_incomplete_files"] += 1
                continue
            if path.suffix.casefold() not in AUDIO_EXTENSIONS:
                continue
            if path.is_file():
                files.append(path)

    files.sort(key=lambda p: p.relative_to(root).as_posix().casefold())
    return files, stats
