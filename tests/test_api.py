"""Tests for the public embedding API (yoto_songbuilder.api)."""

from __future__ import annotations

from yoto_songbuilder import api


def test_target_profile_matches_verified_defaults():
    profile = api.target_profile()
    assert profile["profile_id"] == "yoto-myo-mp3-224"
    assert profile["audio"] == {
        "container": "mp3",
        "codec": "mp3",
        "bitrate_bps": 224000,
        "bitrate_mode": "cbr",
        "sample_rate_hz": 44100,
        "channels": 2,
    }
    limits = profile["limits"]
    assert limits["max_tracks"] == 100
    assert limits["max_track_size_bytes"] == 100_000_000
    assert limits["max_total_duration_seconds"] == 18_000
    assert limits["soft_total_bytes"] == 475_000_000


def test_probe_entry_and_classify_probe_for_lossless_and_target_lossy(tmp_path, make_audio):
    root = tmp_path / "root"
    flac = make_audio(root / "artist" / "song.flac", kind="flac")
    mp3 = make_audio(root / "artist" / "target.mp3", kind="mp3", bitrate=224)

    flac_entry = api.probe_entry(flac, root)
    assert flac_entry["relative_path"] == "artist/song.flac"
    assert flac_entry["probe_ok"] is True
    assert flac_entry["lossless"] is True
    assert flac_entry["action"] == "convert_lossless"
    assert flac_entry["sha256"] and len(flac_entry["sha256"]) == 64
    assert flac_entry["title"] == "Tone 440Hz"
    assert api.output_extension_for(flac_entry) == ".mp3"

    mp3_entry = api.probe_entry(mp3, root)
    assert mp3_entry["probe_ok"] is True
    assert mp3_entry["lossless"] is False
    assert mp3_entry["action"] == "passthrough"
    assert mp3_entry["requires_review"] is False
    assert api.output_extension_for(mp3_entry) == ".mp3"


def test_probe_entry_reports_flagged_lossy_and_corrupt_files(tmp_path, make_audio):
    root = tmp_path / "root"
    low_bitrate = make_audio(root / "low.mp3", kind="mp3", bitrate=128)
    broken = root / "broken.flac"
    broken.write_bytes(b"not audio at all")

    low_entry = api.probe_entry(low_bitrate, root)
    assert low_entry["action"] == "review_lossy_mismatch"
    assert low_entry["requires_review"] is True

    broken_entry = api.probe_entry(broken, root)
    assert broken_entry["probe_ok"] is False
    assert broken_entry["action"] == "probe_failed"
    assert broken_entry["error"]

    action, requires_review, warnings = api.classify_probe(
        {"lossless": False, "codec": "mp3", "bitrate_bps": 128000, "sample_rate_hz": 44100, "channels": 2, "duration_seconds": 1.0}
    )
    assert action == "review_lossy_mismatch" and requires_review is True and warnings


def test_output_filename_and_extension_helpers():
    metadata = {"title": "Here Comes the Sun", "artist": "The Beatles"}
    assert api.output_filename(1, 9, metadata) == "01 - Here Comes the Sun - The Beatles.mp3"
    assert api.output_filename(10, 100, metadata, ".m4a") == "010 - Here Comes the Sun - The Beatles.m4a"
    assert api.output_extension_for({"lossless": False, "extension": ".m4a"}) == ".m4a"
    assert api.target_audio() == api.target_profile()["audio"]


def test_discovery_and_reading_helpers(tmp_path):
    root = tmp_path / "lib"
    (root / "downloading").mkdir(parents=True)
    (root / "downloading" / "skip.mp3").write_bytes(b"x")
    (root / "song.mp3").write_bytes(b"x")
    (root / "song.mp3.part").write_bytes(b"x")
    files, stats = api.discover_audio(root)
    assert [p.name for p in files] == ["song.mp3"]
    assert stats["skipped_incomplete_files"] == 1
    assert api.sha256_file(root / "song.mp3")
    assert ".flac" in api.available_extensions()
    assert "downloading" in api.excluded_directory_names()
    assert ".part" in api.incomplete_suffixes()
