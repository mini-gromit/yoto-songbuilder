import csv
import json
from pathlib import Path

import pytest

from yoto_songbuilder.hashing import sha256_file
from yoto_songbuilder.inventory import build_inventory
from yoto_songbuilder.preparation import (
    load_metadata_overrides,
    prepare_collection,
    select_entries,
)
from yoto_songbuilder.probe import probe_audio


@pytest.fixture
def sample_collection(tmp_path, make_audio):
    root = tmp_path / "complete"
    make_audio(root / "artist" / "album_a" / "first.flac", kind="flac", freq=440)
    make_audio(root / "artist" / "album_b" / "second.flac", kind="flac", freq=660)
    make_audio(root / "artist" / "album_a" / "first_copy.flac", kind="flac", freq=440)
    make_audio(root / "artist" / "mp3_ok" / "target.mp3", kind="mp3", bitrate=224, freq=440)
    make_audio(root / "artist" / "mp3_flagged" / "low.mp3", kind="mp3", bitrate=128, freq=440)
    make_audio(root / "artist" / "m4a" / "track.m4a", kind="m4a", bitrate=128, freq=440)
    manifest = build_inventory(root, workers=2)
    return root, manifest


def _write_playlist(tmp_path: Path, lines: list[str]) -> Path:
    path = tmp_path / "playlist.txt"
    path.write_text("# test playlist\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def _snapshot(root: Path) -> dict:
    return {
        path.relative_to(root).as_posix(): (path.stat().st_size, path.stat().st_mtime_ns, sha256_file(path))
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def test_prepare_dry_run_preserves_order_and_writes_nothing(sample_collection, tmp_path):
    root, manifest = sample_collection
    playlist = _write_playlist(
        tmp_path,
        ["artist/album_b/second.flac", "artist/mp3_ok/target.mp3"],
    )
    output_dir = tmp_path / "prepared"

    plan = prepare_collection(manifest, playlist=playlist, output_dir=output_dir, execute=False)

    assert plan["ok"] is True
    assert plan["executed"] is False
    assert not output_dir.exists()
    assert [item["source_relative_path"] for item in plan["items"]] == [
        "artist/album_b/second.flac",
        "artist/mp3_ok/target.mp3",
    ]
    assert [item["action"] for item in plan["items"]] == ["convert_lossless", "copy_passthrough"]
    assert [item["output_file"] for item in plan["items"]] == [
        "audio/01 - Tone 660Hz - Test Artist.mp3",
        "audio/02 - Tone 440Hz - Test Artist.mp3",
    ]
    assert plan["projection"]["track_count"] == 2


def test_prepare_execute_converts_copies_and_safe_rerun(sample_collection, tmp_path):
    root, manifest = sample_collection
    before = _snapshot(root)
    playlist = _write_playlist(
        tmp_path,
        ["artist/album_a/first.flac", "artist/mp3_ok/target.mp3"],
    )
    output_dir = tmp_path / "prepared"

    plan = prepare_collection(manifest, playlist=playlist, output_dir=output_dir, execute=True)

    assert plan["ok"] is True
    assert plan["executed"] is True
    assert _snapshot(root) == before
    statuses = [item["status"] for item in plan["items"]]
    assert statuses == ["converted", "copied_passthrough"]
    audio_dir = output_dir / "audio"
    assert sorted(path.name for path in audio_dir.iterdir()) == [
        "01 - Tone 440Hz - Test Artist.mp3",
        "02 - Tone 440Hz - Test Artist.mp3",
    ]
    assert list(audio_dir.glob(".tmp-*")) == []

    converted = audio_dir / plan["items"][0]["output_file"].split("/", 1)[1]
    probe = probe_audio(converted)
    assert probe["codec"] == "mp3"
    assert probe["bitrate_bps"] == 224000
    assert probe["sample_rate_hz"] == 44100
    assert probe["channels"] == 2
    assert probe["title"] == "Tone 440Hz"
    assert probe["artist"] == "Test Artist"
    assert probe["album"] == "Test Album"

    copied = audio_dir / plan["items"][1]["output_file"].split("/", 1)[1]
    assert sha256_file(copied) == sha256_file(root / "artist" / "mp3_ok" / "target.mp3")

    json_path = output_dir / "preparation.json"
    csv_path = output_dir / "preparation.csv"
    assert json_path.is_file() and csv_path.is_file()
    saved = json.loads(json_path.read_text(encoding="utf-8"))
    assert saved["summary"]["completed"] == 2
    assert saved["summary"]["failed"] == 0
    assert saved["summary"]["lossless_converted"] == 1
    assert saved["summary"]["lossy_passthrough"] == 1
    assert saved["summary"]["output_codec_counts"] == {"mp3": 2}
    assert saved["summary"]["within_limits"] is True

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert [row["order"] for row in rows] == ["1", "2"]
    assert [row["status"] for row in rows] == ["converted", "copied_passthrough"]
    assert rows[0]["source_codec"] == "flac" and rows[0]["output_codec"] == "mp3"

    mtimes_before = {path.name: path.stat().st_mtime_ns for path in audio_dir.iterdir()}
    rerun = prepare_collection(manifest, playlist=playlist, output_dir=output_dir, execute=True)

    assert rerun["ok"] is True
    assert [item["status"] for item in rerun["items"]] == ["skip_existing", "skip_existing"]
    assert rerun["summary"]["completed"] == 2
    assert rerun["summary"]["skipped_existing"] == 2
    assert {path.name: path.stat().st_mtime_ns for path in audio_dir.iterdir()} == mtimes_before
    assert len(list(audio_dir.iterdir())) == 2

    different_order = _write_playlist(
        tmp_path,
        ["artist/mp3_ok/target.mp3", "artist/album_a/first.flac"],
    )
    mismatch = prepare_collection(
        manifest, playlist=different_order, output_dir=output_dir, execute=True, force=True
    )
    assert mismatch["ok"] is False
    assert mismatch["executed"] is False
    assert any(
        error["limit"] == "output_dir_selection_mismatch"
        for error in mismatch["preflight_errors"]
    )
    assert {path.name: path.stat().st_mtime_ns for path in audio_dir.iterdir()} == mtimes_before


def test_prepare_blocks_flagged_lossy_until_include_flagged(sample_collection, tmp_path):
    root, manifest = sample_collection
    playlist = _write_playlist(
        tmp_path,
        ["artist/mp3_flagged/low.mp3", "artist/m4a/track.m4a"],
    )
    output_dir = tmp_path / "prepared"

    blocked = prepare_collection(manifest, playlist=playlist, output_dir=output_dir, execute=True)

    assert blocked["ok"] is False
    assert blocked["executed"] is False
    assert not output_dir.exists()
    assert [item["status"] for item in blocked["items"]] == ["blocked", "blocked"]
    limits = {error["limit"] for error in blocked["preflight_errors"]}
    assert "flagged" in limits

    prepared = prepare_collection(
        manifest,
        playlist=playlist,
        output_dir=output_dir,
        include_flagged=True,
        execute=True,
    )

    assert prepared["ok"] is True
    assert [item["status"] for item in prepared["items"]] == [
        "copied_flagged_passthrough",
        "copied_flagged_passthrough",
    ]
    assert [item["flagged"] for item in prepared["items"]] == [True, True]
    assert prepared["items"][0]["output_file"].endswith(".mp3")
    assert prepared["items"][1]["output_file"].endswith(".m4a")
    for item in prepared["items"]:
        source = root / item["source_relative_path"]
        output = output_dir / item["output_file"]
        assert sha256_file(output) == sha256_file(source)
    assert prepared["summary"]["flagged_included"] == 2
    assert prepared["summary"]["output_codec_counts"] == {"aac": 1, "mp3": 1}


def test_prepare_missing_duplicate_and_excluded_tracks(sample_collection, tmp_path):
    root, manifest = sample_collection

    missing_playlist = _write_playlist(
        tmp_path, ["artist/album_a/first.flac", "artist/does-not-exist.mp3"]
    )
    plan = prepare_collection(
        manifest, playlist=missing_playlist, output_dir=tmp_path / "out_missing", execute=True
    )
    assert plan["ok"] is False
    assert plan["selection"]["missing"] == ["artist/does-not-exist.mp3"]
    assert any(error["limit"] == "missing_tracks" for error in plan["preflight_errors"])
    assert not (tmp_path / "out_missing").exists()

    duplicate_path_playlist = _write_playlist(
        tmp_path, ["artist/album_a/first.flac", "artist/album_a/first.flac"]
    )
    plan = prepare_collection(
        manifest, playlist=duplicate_path_playlist, output_dir=tmp_path / "out_dup_path"
    )
    assert plan["selection"]["duplicate_paths"] == ["artist/album_a/first.flac"]
    assert any(error["limit"] == "duplicate_paths" for error in plan["preflight_errors"])

    duplicate_content_playlist = _write_playlist(
        tmp_path, ["artist/album_a/first.flac", "artist/album_a/first_copy.flac"]
    )
    plan = prepare_collection(
        manifest, playlist=duplicate_content_playlist, output_dir=tmp_path / "out_dup_content"
    )
    assert len(plan["selection"]["duplicate_content"]) == 1
    assert any(error["limit"] == "duplicate_content" for error in plan["preflight_errors"])

    playlist = _write_playlist(
        tmp_path, ["artist/album_a/first.flac", "artist/album_b/second.flac"]
    )
    plan = prepare_collection(
        manifest,
        playlist=playlist,
        excludes=["artist/album_a/first.flac", "not/in/inventory.flac"],
        output_dir=tmp_path / "out_exclude",
    )
    assert plan["ok"] is True
    assert plan["selection"]["excluded"] == ["artist/album_a/first.flac"]
    assert plan["selection"]["selected_paths"] == ["artist/album_b/second.flac"]
    assert plan["selection"]["unknown_excludes"] == ["not/in/inventory.flac"]
    assert plan["items"][0]["order"] == 1
    assert plan["items"][0]["source_relative_path"] == "artist/album_b/second.flac"


def test_prepare_refuses_existing_user_output_conflict(sample_collection, tmp_path):
    root, manifest = sample_collection
    playlist = _write_playlist(tmp_path, ["artist/album_a/first.flac"])
    output_dir = tmp_path / "prepared"
    audio_dir = output_dir / "audio"
    audio_dir.mkdir(parents=True)
    conflict = audio_dir / "01 - Tone 440Hz - Test Artist.mp3"
    conflict.write_bytes(b"user-owned file")

    plan = prepare_collection(manifest, playlist=playlist, output_dir=output_dir, execute=True)

    assert plan["ok"] is False
    assert plan["executed"] is False
    assert plan["items"][0]["status"] == "blocked"
    assert any(error["limit"] == "output_conflict" for error in plan["preflight_errors"])
    assert conflict.read_bytes() == b"user-owned file"
    assert not (output_dir / "preparation.json").exists()


def test_prepare_failed_conversion_leaves_no_audio_and_rerun_recovers(sample_collection, tmp_path):
    root, manifest = sample_collection
    playlist = _write_playlist(
        tmp_path, ["artist/album_a/first.flac", "artist/album_b/second.flac"]
    )
    output_dir = tmp_path / "prepared"

    failed = prepare_collection(
        manifest,
        playlist=playlist,
        output_dir=output_dir,
        execute=True,
        ffmpeg=str(tmp_path / "missing-ffmpeg.exe"),
    )

    assert failed["ok"] is False
    assert failed["executed"] is True
    assert failed["summary"]["failed"] == 2
    audio_dir = output_dir / "audio"
    assert list(audio_dir.iterdir()) == []
    assert list(audio_dir.glob(".tmp-*")) == []
    saved = json.loads((output_dir / "preparation.json").read_text(encoding="utf-8"))
    assert [item["status"] for item in saved["items"]] == ["failed", "failed"]
    assert all(item["error"] for item in saved["items"])

    recovered = prepare_collection(manifest, playlist=playlist, output_dir=output_dir, execute=True)

    assert recovered["ok"] is True
    assert [item["status"] for item in recovered["items"]] == ["converted", "converted"]
    assert len(list(audio_dir.iterdir())) == 2


def test_prepare_enforces_yoto_limits_before_execution(sample_collection, tmp_path):
    root, manifest = sample_collection
    too_long = json.loads(json.dumps(manifest))
    too_long["entries"][0]["duration_seconds"] = 4000.0
    playlist = _write_playlist(tmp_path, [too_long["entries"][0]["relative_path"]])
    output_dir = tmp_path / "prepared"

    plan = prepare_collection(too_long, playlist=playlist, output_dir=output_dir, execute=True)

    assert plan["ok"] is False
    assert plan["executed"] is False
    assert not output_dir.exists()
    limits = {error["limit"] for error in plan["preflight_errors"]}
    assert "max_track_duration_seconds" in limits
    assert "max_track_size_bytes" in limits
    assert any(violation["limit"] == "max_duration" for violation in plan["projection"]["violations"]) or any(
        error["limit"] == "max_track_duration_seconds" for error in plan["preflight_errors"]
    )


def test_prepare_metadata_overrides_apply_to_output_only(sample_collection, tmp_path):
    root, manifest = sample_collection
    source = root / "artist" / "album_a" / "first.flac"
    source_before = (source.read_bytes(), source.stat().st_mtime_ns)
    playlist = _write_playlist(tmp_path, ["artist/album_a/first.flac"])
    overrides_path = tmp_path / "overrides.json"
    overrides_path.write_text(
        json.dumps(
            {
                "artist/album_a/first.flac": {
                    "title": "Corrected Title",
                    "artist": "Corrected Artist",
                    "album": "Corrected Album",
                    "track": 2,
                },
                "artist/not-selected.flac": {"title": "Unused"},
            }
        ),
        encoding="utf-8",
    )
    overrides = load_metadata_overrides(overrides_path)
    output_dir = tmp_path / "prepared"

    plan = prepare_collection(
        manifest,
        playlist=playlist,
        output_dir=output_dir,
        execute=True,
        metadata_overrides=overrides,
        metadata_overrides_path=overrides_path,
    )

    assert plan["ok"] is True
    assert plan["metadata_overrides"]["applied"] == ["artist/album_a/first.flac"]
    assert plan["metadata_overrides"]["unused"] == ["artist/not-selected.flac"]
    assert any("not in selected playlist" in warning for warning in plan["warnings"])
    item = plan["items"][0]
    assert item["metadata_override_applied"] is True
    assert item["title"] == "Corrected Title"
    assert item["artist"] == "Corrected Artist"
    assert item["album"] == "Corrected Album"
    assert item["track"] == "2"
    assert item["output_file"] == "audio/01 - Corrected Title - Corrected Artist.mp3"
    probe = probe_audio(output_dir / item["output_file"])
    assert probe["title"] == "Corrected Title"
    assert probe["artist"] == "Corrected Artist"
    assert probe["album"] == "Corrected Album"
    assert probe["track"] == "2"
    assert (source.read_bytes(), source.stat().st_mtime_ns) == source_before
    with (output_dir / "preparation.csv").open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["track"] == "2"
    assert rows[0]["title"] == "Corrected Title"


def test_load_metadata_overrides_rejects_invalid_files(tmp_path):
    not_object = tmp_path / "bad1.json"
    not_object.write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        load_metadata_overrides(not_object)

    unknown_key = tmp_path / "bad2.json"
    unknown_key.write_text(
        json.dumps({"a.flac": {"titel": "typo"}}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="unsupported key"):
        load_metadata_overrides(unknown_key)

    non_object_values = tmp_path / "bad3.json"
    non_object_values.write_text(json.dumps({"a.flac": "Title"}), encoding="utf-8")
    with pytest.raises(ValueError):
        load_metadata_overrides(non_object_values)


def test_prepare_track_mode_resolves_single_track_and_missing(sample_collection, tmp_path):
    root, manifest = sample_collection
    output_dir = tmp_path / "pilot"

    plan = prepare_collection(
        manifest, track="artist/album_a/first.flac", output_dir=output_dir, execute=False
    )
    assert plan["ok"] is True
    assert plan["mode"] == "track"
    assert plan["selection"]["selected_paths"] == ["artist/album_a/first.flac"]

    missing = prepare_collection(
        manifest, track="artist/missing.flac", output_dir=output_dir, execute=True
    )
    assert missing["ok"] is False
    assert missing["selection"]["missing"] == ["artist/missing.flac"]
    assert not output_dir.exists()
