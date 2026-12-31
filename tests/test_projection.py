from yoto_songbuilder.playlist import load_playlist
from yoto_songbuilder.projection import project_entries, projected_size_bytes


def _lossy_entry(index: int, duration: float = 180.0, size: int = 5_000_000) -> dict:
    return {
        "relative_path": f"song_{index}.mp3",
        "probe_ok": True,
        "lossless": False,
        "duration_seconds": duration,
        "size_bytes": size,
    }


def test_projected_size_lossless_uses_target_bitrate():
    entry = {
        "probe_ok": True,
        "lossless": True,
        "duration_seconds": 10.0,
        "size_bytes": 5_000_000,
    }
    assert projected_size_bytes(entry) == round(10.0 * 224_000 / 8)
    assert projected_size_bytes(entry) == 280_000


def test_projected_size_lossy_uses_existing_size_and_handles_failures():
    lossy = {
        "probe_ok": True,
        "lossless": False,
        "duration_seconds": 10.0,
        "size_bytes": 123_456,
    }
    assert projected_size_bytes(lossy) == 123_456
    assert projected_size_bytes({"probe_ok": False, "lossless": False, "size_bytes": 1}) is None
    assert (
        projected_size_bytes(
            {"probe_ok": True, "lossless": True, "duration_seconds": None, "size_bytes": 1}
        )
        is None
    )


def test_project_entries_small_playlist_within_limits():
    entries = [_lossy_entry(index) for index in range(5)]
    result = project_entries(entries)

    assert result["track_count"] == 5
    assert result["projected_size_bytes"] == 25_000_000
    assert result["projected_size_mb"] == 25.0
    assert result["projected_duration_seconds"] == 900.0
    assert result["within_limits"] is True
    assert result["within_soft_storage_ceiling"] is True
    assert result["violations"] == []
    assert result["warnings"] == []


def test_project_entries_flags_soft_ceiling_and_total_limits():
    entries = [
        {
            "relative_path": f"track_{index}.flac",
            "probe_ok": True,
            "lossless": True,
            "duration_seconds": 300.0,
            "size_bytes": 1,
        }
        for index in range(71)
    ]
    result = project_entries(entries)

    per_track = round(300.0 * 224_000 / 8)
    assert result["track_count"] == 71
    assert result["projected_size_bytes"] == 71 * per_track
    assert result["projected_size_bytes"] > 500_000_000
    assert result["projected_duration_seconds"] == 21_300.0
    assert result["within_limits"] is False
    assert result["within_soft_storage_ceiling"] is False
    violation_limits = {violation["limit"] for violation in result["violations"]}
    assert {"max_total_bytes", "max_total_duration_seconds"} <= violation_limits
    assert any("soft planning ceiling" in warning for warning in result["warnings"])
    assert any("target of 70" in warning for warning in result["warnings"])


def test_project_entries_flags_per_track_limits():
    entries = [
        {
            "relative_path": "long.flac",
            "probe_ok": True,
            "lossless": True,
            "duration_seconds": 3601.0,
            "size_bytes": 1,
        },
        {
            "relative_path": "big.mp3",
            "probe_ok": True,
            "lossless": False,
            "duration_seconds": 10.0,
            "size_bytes": 100_000_001,
        },
    ]
    result = project_entries(entries)

    violation_limits = {violation["limit"] for violation in result["violations"]}
    assert "max_track_duration_seconds" in violation_limits
    assert "max_track_size_bytes" in violation_limits
    assert result["within_limits"] is False


def test_load_playlist_matches_relative_paths_and_reports_missing(tmp_path):
    entries = [
        {"relative_path": "artist/song.mp3"},
        {"relative_path": "artist/other.flac"},
    ]
    playlist = tmp_path / "playlist.txt"
    playlist.write_text(
        "# selected tracks\nartist\\song.mp3\n\nmissing/song.mp3\n./artist/other.flac\n",
        encoding="utf-8",
    )

    selected, missing = load_playlist(playlist, entries)

    assert [entry["relative_path"] for entry in selected] == [
        "artist/song.mp3",
        "artist/other.flac",
    ]
    assert missing == ["missing/song.mp3"]
