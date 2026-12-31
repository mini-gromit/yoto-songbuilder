from pathlib import Path

import pytest

from yoto_songbuilder.converter import (
    ConversionError,
    OutputConflictError,
    ValidationError,
    build_output_filename,
    convert_track,
    resolve_metadata,
    sanitize_filename_component,
    validate_mp3_output,
)
from yoto_songbuilder.hashing import sha256_file
from yoto_songbuilder.inventory import build_inventory
from yoto_songbuilder.probe import probe_audio


@pytest.fixture
def flac_source(tmp_path, make_audio):
    root = tmp_path / "complete"
    make_audio(root / "artist" / "album" / "tone.flac", kind="flac", freq=440)
    manifest = build_inventory(root, workers=1)
    return manifest, manifest["entries"][0], root


def test_metadata_and_filename_cleanup():
    assert resolve_metadata(
        {"relative_path": "a/My_Song_Title.flac", "title": None, "artist": "  A   Artist  ", "album": None}
    ) == {"title": "My Song Title", "artist": "A Artist", "album": None}
    assert resolve_metadata({"relative_path": "a/song.mp3", "title": "  Bad\x00  Title\t", "artist": None, "album": "Al"}) == {
        "title": "Bad Title",
        "artist": None,
        "album": "Al",
    }
    assert sanitize_filename_component('A/B:C? "D"*') == "A B C D"
    assert sanitize_filename_component("trailing...  ") == "trailing"
    assert sanitize_filename_component("x" * 200, max_length=20) == "x" * 20
    filename = build_output_filename(
        1, 49, {"title": "A/B:C?", "artist": "Art*ist", "album": None}, ".mp3"
    )
    assert filename == "01 - A B C - Art ist.mp3"
    assert build_output_filename(7, 100, {"title": "T", "artist": None, "album": None}) == "007 - T.mp3"


def test_resolve_metadata_applies_overrides():
    entry = {"relative_path": "a/song.flac", "title": "Old", "artist": "Old Artist", "album": "Old Album"}
    metadata = resolve_metadata(
        entry,
        {"title": "New Title", "artist": "New Artist", "album": "New Album", "track": 2},
    )
    assert metadata == {
        "title": "New Title",
        "artist": "New Artist",
        "album": "New Album",
        "track": "2",
    }
    assert resolve_metadata(entry) == {"title": "Old", "artist": "Old Artist", "album": "Old Album"}


def test_convert_lossless_flac_to_target_mp3(flac_source, tmp_path):
    manifest, entry, root = flac_source
    source = root / entry["relative_path"]
    source_before = (source.read_bytes(), source.stat().st_mtime_ns)
    metadata = resolve_metadata(entry)
    output = tmp_path / "out" / "audio" / build_output_filename(1, 1, metadata)

    result = convert_track(source, output, entry, metadata)

    assert result["output_action"] == "convert_lossless"
    assert output.is_file()
    assert result["output_size_bytes"] == output.stat().st_size
    assert result["output_sha256"] == sha256_file(output)
    assert result["validation"] == {"ok": True, "errors": []}
    assert list(output.parent.glob(".tmp-*")) == []

    probe = probe_audio(output)
    assert probe["codec"] == "mp3"
    assert probe["bitrate_bps"] == 224000
    assert probe["sample_rate_hz"] == 44100
    assert probe["channels"] == 2
    assert probe["duration_seconds"] == pytest.approx(entry["duration_seconds"], abs=0.5)
    assert probe["title"] == "Tone 440Hz"
    assert probe["artist"] == "Test Artist"
    assert probe["album"] == "Test Album"

    assert (source.read_bytes(), source.stat().st_mtime_ns) == source_before

    with pytest.raises(OutputConflictError):
        convert_track(source, output, entry, metadata)

    rerun = convert_track(source, output, entry, metadata, overwrite=True)
    assert rerun["validation"]["ok"] is True
    assert output.is_file()


def test_convert_wav_uses_fallback_title(tmp_path, make_audio):
    root = tmp_path / "complete"
    make_audio(root / "My_Song.wav", kind="wav", freq=440)
    manifest = build_inventory(root, workers=1)
    entry = manifest["entries"][0]
    metadata = resolve_metadata(entry)
    assert metadata["title"] == "My Song"
    output = tmp_path / "out" / "01 - My Song.mp3"

    result = convert_track(root / entry["relative_path"], output, entry, metadata)

    assert result["validation"]["ok"] is True
    probe = probe_audio(output)
    assert probe["codec"] == "mp3"
    assert probe["title"] == "My Song"
    assert probe["artist"] is None


def test_passthrough_lossy_copies_bytes_without_reencoding(tmp_path, make_audio):
    root = tmp_path / "complete"
    make_audio(root / "low.mp3", kind="mp3", bitrate=128, freq=440)
    manifest = build_inventory(root, workers=1)
    entry = manifest["entries"][0]
    assert entry["action"] == "review_lossy_mismatch"
    source = root / entry["relative_path"]
    output = tmp_path / "out" / "01 - Tone 440Hz - Test Artist.mp3"

    result = convert_track(source, output, entry, resolve_metadata(entry))

    assert result["output_action"] == "copy_flagged_passthrough"
    assert result["validation"]["ok"] is True
    assert sha256_file(output) == sha256_file(source) == entry["sha256"]
    assert probe_audio(output)["bitrate_bps"] == 128000


def test_conversion_failure_leaves_no_output_or_temp_file(flac_source, tmp_path):
    manifest, entry, root = flac_source
    output = tmp_path / "out" / "audio" / "01 - tone.mp3"

    with pytest.raises(ConversionError):
        convert_track(
            root / entry["relative_path"],
            output,
            entry,
            resolve_metadata(entry),
            ffmpeg=str(tmp_path / "missing-ffmpeg.exe"),
        )

    assert not output.exists()
    assert list(output.parent.glob(".tmp-*")) == []


def test_truncated_lossless_source_is_not_silently_promoted(flac_source, tmp_path):
    manifest, entry, root = flac_source
    original = root / entry["relative_path"]
    truncated = tmp_path / "truncated_source.flac"
    data = original.read_bytes()
    truncated.write_bytes(data[: max(64, len(data) // 2)])
    output = tmp_path / "out" / "audio" / "01 - broken.mp3"

    with pytest.raises(ConversionError):
        convert_track(truncated, output, entry, resolve_metadata(entry))

    assert not output.exists()
    assert list(output.parent.glob(".tmp-*")) == []


def test_validate_mp3_rejects_wrong_bitrate_and_tags(tmp_path, make_audio):
    path = make_audio(tmp_path / "low.mp3", kind="mp3", bitrate=128, freq=440)
    validation = validate_mp3_output(
        path,
        expected_duration=0.25,
        expected_metadata={"title": "Wrong Title", "artist": "Test Artist", "album": "Test Album"},
    )
    assert validation["ok"] is False
    assert any("bitrate" in error for error in validation["errors"])
    assert any("title" in error for error in validation["errors"])
