import hashlib
from pathlib import Path

import pytest

from yoto_songbuilder.inventory import build_inventory


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    digest.update(path.read_bytes())
    return digest.hexdigest()


@pytest.fixture
def sample_source(tmp_path, make_audio):
    root = tmp_path / "complete"
    make_audio(root / "a" / "album" / "tone.flac", kind="flac", freq=440)
    make_audio(root / "a" / "other" / "tone_copy.flac", kind="flac", freq=440)
    make_audio(root / "b" / "album" / "tone.flac", kind="flac", freq=880)
    make_audio(root / "c" / "mp3_ok" / "good.mp3", kind="mp3", bitrate=224, freq=440)
    make_audio(root / "c" / "mp3_low" / "low.mp3", kind="mp3", bitrate=128, freq=440)
    make_audio(root / "d" / "m4a" / "track.m4a", kind="m4a", bitrate=128, freq=440)
    make_audio(root / "e" / "wave" / "tone.wav", kind="wav", freq=440)
    corrupt = root / "broken" / "corrupt.mp3"
    corrupt.parent.mkdir(parents=True, exist_ok=True)
    corrupt.write_bytes(b"not really an mp3 file")
    zero = root / "broken" / "zero.flac"
    zero.write_bytes(b"")
    make_audio(root / "c" / "downloading" / "ignored.mp3", kind="mp3", bitrate=224)
    make_audio(root / "c" / "partial.mp3.part", kind="mp3", bitrate=224)
    return root


def _snapshot(root: Path) -> dict:
    result = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            stat = path.stat()
            result[path.relative_to(root).as_posix()] = (
                stat.st_size,
                stat.st_mtime_ns,
                _sha256(path),
            )
    return result


def test_inventory_captures_metadata_and_classifies(sample_source):
    root = sample_source
    before = _snapshot(root)

    manifest = build_inventory(root, workers=2)

    assert _snapshot(root) == before

    entries = {entry["relative_path"]: entry for entry in manifest["entries"]}
    summary = manifest["summary"]

    assert summary["discovered_audio_files"] == 9
    assert summary["probed_ok"] == 7
    assert summary["probe_failed"] == 2
    assert summary["lossless_files"] == 4
    assert summary["lossy_files"] == 3
    assert summary["codec_counts"] == {
        "aac": 1,
        "flac": 3,
        "mp3": 2,
        "pcm_s16le": 1,
    }
    assert summary["action_counts"] == {
        "convert_lossless": 4,
        "passthrough": 1,
        "probe_failed": 2,
        "review_lossy_mismatch": 2,
    }
    assert summary["requires_review_count"] == 4
    assert summary["total_source_bytes"] == sum(
        path.stat().st_size
        for path in root.rglob("*")
        if path.is_file() and not path.name.endswith(".part") and "downloading" not in path.parts
    )

    flac = entries["a/album/tone.flac"]
    assert flac["probe_ok"] is True
    assert flac["container_format"] == "flac"
    assert flac["codec"] == "flac"
    assert flac["lossless"] is True
    assert flac["audio_class"] == "lossless"
    assert flac["action"] == "convert_lossless"
    assert flac["requires_review"] is False
    assert flac["sample_rate_hz"] == 44100
    assert flac["channels"] == 2
    assert flac["duration_seconds"] == pytest.approx(0.25, abs=0.05)
    assert flac["size_bytes"] == (root / "a" / "album" / "tone.flac").stat().st_size
    assert len(flac["sha256"]) == 64
    assert flac["title"] == "Tone 440Hz"
    assert flac["artist"] == "Test Artist"
    assert flac["album"] == "Test Album"

    wav = entries["e/wave/tone.wav"]
    assert wav["lossless"] is True
    assert wav["codec"].startswith("pcm_")
    assert wav["action"] == "convert_lossless"

    mp3_ok = entries["c/mp3_ok/good.mp3"]
    assert mp3_ok["lossless"] is False
    assert mp3_ok["codec"] == "mp3"
    assert mp3_ok["bitrate_bps"] == 224000
    assert mp3_ok["action"] == "passthrough"
    assert mp3_ok["requires_review"] is False
    assert mp3_ok["warnings"] == []

    mp3_low = entries["c/mp3_low/low.mp3"]
    assert mp3_low["bitrate_bps"] == 128000
    assert mp3_low["action"] == "review_lossy_mismatch"
    assert mp3_low["requires_review"] is True
    assert any("preserve without re-encoding" in w for w in mp3_low["warnings"])

    m4a = entries["d/m4a/track.m4a"]
    assert m4a["codec"] == "aac"
    assert m4a["lossless"] is False
    assert m4a["action"] == "review_lossy_mismatch"
    assert m4a["requires_review"] is True

    corrupt = entries["broken/corrupt.mp3"]
    assert corrupt["probe_ok"] is False
    assert corrupt["action"] == "probe_failed"
    assert corrupt["requires_review"] is True
    assert "ffprobe failed" in corrupt["error"]

    zero = entries["broken/zero.flac"]
    assert zero["probe_ok"] is False
    assert zero["action"] == "probe_failed"

    failure_paths = {failure["relative_path"] for failure in manifest["failures"]}
    assert failure_paths == {"broken/corrupt.mp3", "broken/zero.flac"}


def test_inventory_detects_duplicates_and_filename_collisions(sample_source):
    root = sample_source
    manifest = build_inventory(root, workers=1)
    entries = {entry["relative_path"]: entry for entry in manifest["entries"]}
    summary = manifest["summary"]

    assert summary["duplicate_group_count"] == 1
    assert summary["duplicate_extra_files"] == 1
    group = summary["duplicate_groups"][0]
    assert group["paths"] == ["a/album/tone.flac", "a/other/tone_copy.flac"]
    assert group["sha256"] == entries["a/album/tone.flac"]["sha256"]
    assert group["wasted_bytes"] == entries["a/album/tone.flac"]["size_bytes"]
    assert summary["duplicate_wasted_bytes"] == group["wasted_bytes"]

    assert entries["a/album/tone.flac"]["is_duplicate"] is False
    assert entries["a/other/tone_copy.flac"]["is_duplicate"] is True
    assert entries["a/other/tone_copy.flac"]["duplicate_of"] == "a/album/tone.flac"
    assert entries["b/album/tone.flac"]["is_duplicate"] is False
    assert entries["b/album/tone.flac"]["sha256"] != entries["a/album/tone.flac"]["sha256"]

    assert summary["filename_collision_count"] == 1
    collision = summary["filename_collisions"][0]
    assert collision["filename"] == "tone.flac"
    assert collision["paths"] == ["a/album/tone.flac", "b/album/tone.flac"]

    # Unique collection projection excludes duplicate extras and failed probes.
    projection = manifest["projection_all_unique"]
    assert projection["track_count"] == 6
    assert projection["unresolved_size_count"] == 0
    assert projection["within_limits"] is True
    assert projection["within_soft_storage_ceiling"] is True


def test_inventory_handles_empty_source(tmp_path):
    root = tmp_path / "complete"
    root.mkdir()
    manifest = build_inventory(root, workers=1)
    assert manifest["summary"]["discovered_audio_files"] == 0
    assert manifest["entries"] == []
    assert manifest["projection_all_unique"]["track_count"] == 0
    assert manifest["projection_all_unique"]["within_limits"] is True
