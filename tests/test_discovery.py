from pathlib import Path

import pytest

from yoto_songbuilder.discovery import discover_audio, is_incomplete_filename


def test_discovery_recurses_and_excludes_downloading_and_incomplete(tmp_path, make_audio):
    root = tmp_path / "complete"
    make_audio(root / "artist" / "album" / "song.wav")
    make_audio(root / "artist" / "song.flac", kind="flac")
    make_audio(root / "artist" / "downloading" / "partial.mp3", kind="mp3")
    make_audio(root / "DOWNLOADING" / "other.mp3", kind="mp3")
    make_audio(root / "artist" / "in_progress.mp3.part", kind="mp3")
    (root / "artist" / "notes.txt").parent.mkdir(parents=True, exist_ok=True)
    (root / "artist" / "notes.txt").write_text("not audio", encoding="utf-8")

    files, stats = discover_audio(root)
    relative = [path.relative_to(root.resolve()).as_posix() for path in files]

    assert relative == ["artist/album/song.wav", "artist/song.flac"]
    assert stats["skipped_incomplete_files"] == 1
    assert not any("downloading" in path.parts for path in files)


def test_discovery_refuses_downloading_root(tmp_path, make_audio):
    root = tmp_path / "downloading"
    make_audio(root / "song.mp3", kind="mp3")
    with pytest.raises(ValueError):
        discover_audio(root)


def test_scoped_discovery_ignores_sibling_downloading_directory(tmp_path, make_audio):
    complete = tmp_path / "complete"
    sibling = tmp_path / "downloading"
    make_audio(complete / "song.wav")
    make_audio(sibling / "secret.mp3", kind="mp3")

    files, _ = discover_audio(complete)

    assert [path.name for path in files] == ["song.wav"]
    assert all(sibling not in path.parents for path in files)


def test_incomplete_filename_detection():
    assert is_incomplete_filename("song.mp3.part")
    assert is_incomplete_filename("SONG.FLAC.PARTIAL")
    assert is_incomplete_filename("thing.wav.tmp")
    assert is_incomplete_filename("download.crdownload")
    assert not is_incomplete_filename("song.mp3")
    assert not is_incomplete_filename("song.partial.mp3")
