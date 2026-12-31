import json

from yoto_songbuilder.cli import main


def test_inventory_dry_run_writes_nothing_and_reports(tmp_path, make_audio, capsys):
    source = tmp_path / "complete"
    make_audio(source / "artist" / "song.flac", kind="flac")
    manifest_dir = tmp_path / "output" / "manifests"

    code = main(
        [
            "inventory",
            "--source",
            str(source),
            "--manifest-dir",
            str(manifest_dir),
            "--workers",
            "1",
            "--dry-run",
        ]
    )

    output = capsys.readouterr().out
    assert code == 0
    assert "dry-run (no manifests written)" in output
    assert "Discovered audio files: 1" in output
    assert "Codec breakdown: flac=1" in output
    assert "Unique collection projection: 1 tracks" in output
    assert not manifest_dir.exists()


def test_inventory_writes_manifests_and_project_reads_playlist(tmp_path, make_audio, capsys):
    source = tmp_path / "complete"
    make_audio(source / "artist" / "song.mp3", kind="mp3", bitrate=224, freq=440)
    make_audio(source / "artist" / "tone.flac", kind="flac", freq=440)
    manifest_dir = tmp_path / "output" / "manifests"

    code = main(
        [
            "inventory",
            "--source",
            str(source),
            "--manifest-dir",
            str(manifest_dir),
            "--workers",
            "1",
            "--write-manifests",
        ]
    )
    output = capsys.readouterr().out
    assert code == 0
    assert "manifests written" in output
    manifest_path = manifest_dir / "inventory.json"
    assert manifest_path.is_file()
    assert (manifest_dir / "inventory.csv").is_file()

    code = main(
        [
            "inventory",
            "--source",
            str(source),
            "--manifest-dir",
            str(manifest_dir),
            "--workers",
            "1",
            "--write-manifests",
        ]
    )
    error = capsys.readouterr().err
    assert code == 2
    assert "Error:" in error and "--force" in error

    code = main(["project", "--manifest", str(manifest_path), "--json"])
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["projection"]["track_count"] == 2

    playlist = tmp_path / "playlist.txt"
    playlist.write_text("artist/song.mp3\n", encoding="utf-8")
    code = main(
        [
            "project",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
            "--json",
        ]
    )
    data = json.loads(capsys.readouterr().out)
    assert code == 0
    assert data["projection"]["track_count"] == 1
    assert data["projection"]["projected_duration_seconds"] > 0
    assert data["projection"]["within_limits"] is True

    playlist.write_text("artist/missing.mp3\n", encoding="utf-8")
    code = main(
        [
            "project",
            "--manifest",
            str(manifest_path),
            "--playlist",
            str(playlist),
        ]
    )
    error = capsys.readouterr().err
    assert code == 2
    assert "not found" in error
    assert "artist/missing.mp3" in error
