import csv
import json

import pytest

from yoto_songbuilder.inventory import build_inventory, load_manifest, write_manifests


def test_write_manifests_creates_json_and_csv_and_refuses_overwrite(tmp_path, make_audio):
    source = tmp_path / "complete"
    make_audio(source / "artist" / "song.flac", kind="flac", freq=440)
    make_audio(source / "artist" / "other.wav", kind="wav", freq=660)
    manifest = build_inventory(source, workers=1)
    out_dir = tmp_path / "output" / "manifests"

    json_path, csv_path = write_manifests(manifest, out_dir)

    assert json_path == out_dir / "inventory.json"
    assert csv_path == out_dir / "inventory.csv"
    assert json_path.is_file() and csv_path.is_file()
    assert sorted(path.name for path in out_dir.iterdir()) == ["inventory.csv", "inventory.json"]

    loaded = load_manifest(json_path)
    assert loaded["schema_version"] == 1
    assert loaded["summary"]["discovered_audio_files"] == 2
    assert loaded["yoto_limits"]["max_tracks"] == 100
    assert loaded["yoto_limits"]["max_total_mb"] == 500.0
    assert loaded["source_root"] == str(source.resolve())

    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 2
    assert set(rows[0]) == set(
        [
            "relative_path",
            "filename",
            "extension",
            "size_bytes",
            "sha256",
            "probe_ok",
            "audio_class",
            "codec",
            "container_format",
            "bitrate_bps",
            "sample_rate_hz",
            "channels",
            "duration_seconds",
            "lossless",
            "action",
            "requires_review",
            "is_duplicate",
            "duplicate_of",
            "title",
            "artist",
            "album",
            "warnings",
            "error",
        ]
    )
    by_path = {row["relative_path"]: row for row in rows}
    assert by_path["artist/song.flac"]["probe_ok"] == "true"
    assert by_path["artist/song.flac"]["lossless"] == "true"
    assert by_path["artist/song.flac"]["audio_class"] == "lossless"
    assert by_path["artist/song.flac"]["action"] == "convert_lossless"

    original_json = json_path.read_bytes()
    with pytest.raises(FileExistsError) as error:
        write_manifests(manifest, out_dir)
    assert "--force" in str(error.value)
    assert json_path.read_bytes() == original_json

    manifest["summary"]["discovered_audio_files"] = 99
    write_manifests(manifest, out_dir, force=True)
    assert load_manifest(json_path)["summary"]["discovered_audio_files"] == 99
    assert not list(out_dir.glob("*.tmp"))
