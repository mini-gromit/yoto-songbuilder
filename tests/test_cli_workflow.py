import csv
import json
import struct
import zlib
from pathlib import Path

from yoto_songbuilder.cli import main
from yoto_songbuilder.inventory import build_inventory, write_manifests


def _chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


def _write_png(path: Path, width=16, height=16) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            inside = 4 <= x < width - 4 and 4 <= y < height - 4
            raw.extend((255, 80, 40, 255) if inside else (0, 0, 0, 0))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw)))
        + _chunk(b"IEND", b"")
    )
    return path


def _inventory_fixture(tmp_path, make_audio):
    source = tmp_path / "complete"
    make_audio(source / "artist" / "one.flac", kind="flac", freq=440)
    make_audio(source / "artist" / "two.flac", kind="flac", freq=660)
    make_audio(source / "artist" / "low.mp3", kind="mp3", bitrate=128, freq=440)
    manifest = build_inventory(source, workers=1)
    manifest_dir = tmp_path / "output" / "manifests"
    json_path, _ = write_manifests(manifest, manifest_dir)
    return source, json_path


def test_cli_prepare_dry_run_execute_pilot_and_missing(tmp_path, make_audio, capsys):
    source, manifest_path = _inventory_fixture(tmp_path, make_audio)
    output_dir = tmp_path / "prepared"
    playlist = tmp_path / "playlist.txt"
    playlist.write_text("artist/one.flac\nartist/two.flac\n", encoding="utf-8")

    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
            "--output-dir",
            str(output_dir),
            "--dry-run",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "Playlist preparation [dry-run" in output
    assert "Selected tracks: 2" in output
    assert not output_dir.exists()

    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
            "--output-dir",
            str(output_dir),
            "--execute",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "Playlist preparation [executed]" in output
    assert "completed=2, failed=0" in output
    assert (output_dir / "audio").is_dir()
    assert (output_dir / "preparation.json").is_file()
    assert (output_dir / "preparation.csv").is_file()
    rows = list(csv.DictReader((output_dir / "preparation.csv").open(encoding="utf-8")))
    assert len(rows) == 2

    pilot_dir = tmp_path / "pilot"
    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--track",
            "artist/one.flac",
            "--output-dir",
            str(pilot_dir),
            "--execute",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "Pilot preparation [executed]" in output
    assert len(list((pilot_dir / "audio").iterdir())) == 1

    flagged_playlist = tmp_path / "flagged.txt"
    flagged_playlist.write_text("artist/low.mp3\n", encoding="utf-8")
    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(flagged_playlist),
            "--output-dir",
            str(tmp_path / "flagged_out"),
            "--execute",
        ]
    )
    output = capsys.readouterr().out
    assert code == 2
    assert "FLAGGED" in output
    assert "Preflight errors:" in output
    assert not (tmp_path / "flagged_out").exists()

    missing_playlist = tmp_path / "missing.txt"
    missing_playlist.write_text("artist/one.flac\nartist/not-there.flac\n", encoding="utf-8")
    missing_report = tmp_path / "reports" / "missing.json"
    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(missing_playlist),
            "--output-dir",
            str(tmp_path / "missing_out"),
            "--dry-run",
            "--missing-report",
            str(missing_report),
        ]
    )
    output = capsys.readouterr().out
    assert code == 2
    assert "Missing tracks (not found in source inventory): 1" in output
    assert "MISSING artist/not-there.flac" in output
    assert "Missing-track report:" in output
    assert not (tmp_path / "missing_out").exists()
    report = json.loads(missing_report.read_text(encoding="utf-8"))
    assert report["missing"] == ["artist/not-there.flac"]
    assert report["selected_paths"] == ["artist/one.flac"]

    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(missing_playlist),
            "--output-dir",
            str(tmp_path / "missing_out"),
            "--dry-run",
            "--missing-report",
            str(missing_report),
        ]
    )
    error = capsys.readouterr().err
    assert code == 2
    assert "already exists" in error


def test_cli_prepare_metadata_overrides(tmp_path, make_audio, capsys):
    source, manifest_path = _inventory_fixture(tmp_path, make_audio)
    playlist = tmp_path / "playlist.txt"
    playlist.write_text("artist/one.flac\n", encoding="utf-8")
    overrides = tmp_path / "overrides.json"
    overrides.write_text(
        json.dumps(
            {
                "artist/one.flac": {
                    "title": "New Title",
                    "artist": "New Artist",
                    "album": "New Album",
                    "track": 2,
                }
            }
        ),
        encoding="utf-8",
    )
    output_dir = tmp_path / "prepared"

    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
            "--metadata-overrides",
            str(overrides),
            "--output-dir",
            str(output_dir),
            "--execute",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "Metadata overrides applied: artist/one.flac" in output
    manifest = json.loads((output_dir / "preparation.json").read_text(encoding="utf-8"))
    item = manifest["items"][0]
    assert item["title"] == "New Title"
    assert item["artist"] == "New Artist"
    assert item["album"] == "New Album"
    assert item["track"] == "2"
    assert item["output_file"] == "audio/01 - New Title - New Artist.mp3"

    bad_overrides = tmp_path / "bad_overrides.json"
    bad_overrides.write_text(json.dumps({"artist/one.flac": {"bad": "x"}}), encoding="utf-8")
    code = main(
        [
            "prepare",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
            "--metadata-overrides",
            str(bad_overrides),
            "--output-dir",
            str(tmp_path / "other"),
            "--dry-run",
        ]
    )
    error = capsys.readouterr().err
    assert code == 2
    assert "invalid metadata overrides file" in error


def test_cli_project_excludes(tmp_path, make_audio, capsys):
    source, manifest_path = _inventory_fixture(tmp_path, make_audio)
    playlist = tmp_path / "playlist.txt"
    playlist.write_text("artist/one.flac\nartist/two.flac\n", encoding="utf-8")

    code = main(
        [
            "project",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
            "--exclude",
            "artist/one.flac",
            "--json",
        ]
    )
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["projection"]["track_count"] == 1


def test_cli_artwork_validate_reference_set_and_status(tmp_path, make_audio, capsys):
    source, manifest_path = _inventory_fixture(tmp_path, make_audio)
    prepared_dir = tmp_path / "prepared"
    playlist = tmp_path / "playlist.txt"
    playlist.write_text("artist/one.flac\n", encoding="utf-8")
    assert (
        main(
            [
                "prepare",
                "--manifest",
                str(manifest_path),
                "--playlist",
                str(playlist),
                "--output-dir",
                str(prepared_dir),
                "--execute",
            ]
        )
        == 0
    )
    capsys.readouterr()

    reference_dir = tmp_path / "icons"
    _write_png(reference_dir / "001.png")
    bad = reference_dir / "bad.png"
    bad.write_bytes(b"not png")

    code = main(
        ["artwork", "validate", str(reference_dir / "001.png"), "--json"]
    )
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["ok"] is True and data["width"] == 16 and data["has_transparency"] is True

    code = main(["artwork", "validate", str(bad)])
    output = capsys.readouterr().out
    assert code == 1
    assert "Valid: NO" in output

    code = main(["artwork", "reference", "--reference-dir", str(reference_dir), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert [icon["name"] for icon in data["icons"]] == ["001.png", "bad.png"]
    assert data["icons"][0]["validation"]["ok"] is True
    assert data["icons"][1]["validation"]["ok"] is False

    code = main(
        [
            "artwork",
            "set",
            "--prepared-dir",
            str(prepared_dir),
            "--track",
            "1",
            "--image",
            "001.png",
            "--reference-dir",
            str(reference_dir),
            "--source",
            "test reference",
            "--license",
            "CC0",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "track-01 -> artwork/icons/01.png" in output
    assert (prepared_dir / "artwork" / "icons" / "01.png").is_file()
    assert (reference_dir / "001.png").is_file()

    code = main(
        [
            "artwork",
            "set",
            "--prepared-dir",
            str(prepared_dir),
            "--playlist",
            "--image",
            "001.png",
            "--reference-dir",
            str(reference_dir),
        ]
    )
    assert code == 0
    capsys.readouterr()

    code = main(["artwork", "status", "--prepared-dir", str(prepared_dir), "--json"])
    status = json.loads(capsys.readouterr().out)
    assert code == 0
    assert status["complete"] is True
    assert status["required"] == 2
    assert status["associated_count"] == 2

    code = main(
        [
            "artwork",
            "set",
            "--prepared-dir",
            str(prepared_dir),
            "--track",
            "1",
            "--image",
            "001.png",
            "--reference-dir",
            str(reference_dir),
        ]
    )
    error = capsys.readouterr().err
    assert code == 2
    assert "already associated" in error
