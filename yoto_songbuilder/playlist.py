"""Playlist selection kept separate from source discovery."""

from __future__ import annotations

from pathlib import Path


def normalize_playlist_path(value: str) -> str:
    normalized = value.strip().replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


_normalize_playlist_path = normalize_playlist_path


def load_playlist(
    playlist_path: Path | str,
    entries: list[dict],
) -> tuple[list[dict], list[str]]:
    """Resolve newline-separated source-relative paths against inventory entries.

    Blank lines and lines beginning with ``#`` are ignored. Returns the matched
    entries in playlist order and a list of missing paths.
    """
    lines = Path(playlist_path).read_text(encoding="utf-8-sig").splitlines()
    lookup = {entry["relative_path"].casefold(): entry for entry in entries}

    selected: list[dict] = []
    missing: list[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        normalized = _normalize_playlist_path(line)
        entry = lookup.get(normalized.casefold())
        if entry is None:
            missing.append(normalized)
        else:
            selected.append(entry)
    return selected, missing
