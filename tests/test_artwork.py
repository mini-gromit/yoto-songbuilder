import json
import struct
import zlib
from pathlib import Path

import pytest

from yoto_songbuilder.artwork import (
    ArtworkError,
    artwork_status,
    set_artwork,
    validate_artwork,
)


def _chunk(chunk_type: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + chunk_type
        + data
        + struct.pack(">I", zlib.crc32(chunk_type + data) & 0xFFFFFFFF)
    )


def write_png(path: Path, width=16, height=16, color_type=6, background=None, fg=(255, 80, 40, 255)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if color_type == 6:
        bg = background if background is not None else (0, 0, 0, 0)
        pixel_bytes = 4
    elif color_type == 2:
        bg = background if background is not None else (200, 40, 40)
        pixel_bytes = 3
    else:
        raise ValueError("unsupported test png color type")
    raw = bytearray()
    for y in range(height):
        raw.append(0)
        for x in range(width):
            is_fg = 4 <= x < width - 4 and 4 <= y < height - 4
            pixel = fg if is_fg else bg
            raw.extend(pixel[:pixel_bytes])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    data = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", zlib.compress(bytes(raw)))
        + _chunk(b"IEND", b"")
    )
    path.write_bytes(data)
    return path


@pytest.fixture
def prepared_dir(tmp_path):
    prepared = tmp_path / "prepared"
    prepared.mkdir()
    manifest = {
        "schema_version": 1,
        "items": [
            {
                "order": 1,
                "source_relative_path": "artist/one.flac",
                "title": "Song One",
                "artist": "Artist A",
            },
            {
                "order": 2,
                "source_relative_path": "artist/two.mp3",
                "title": "Song Two",
                "artist": "Artist B",
            },
        ],
    }
    (prepared / "preparation.json").write_text(json.dumps(manifest), encoding="utf-8")
    return prepared


def test_validate_valid_16x16_transparent_png(tmp_path):
    image = write_png(tmp_path / "icon.png")
    validation = validate_artwork(image)
    assert validation["ok"] is True
    assert validation["format"] == "png"
    assert validation["width"] == 16
    assert validation["height"] == 16
    assert validation["has_transparency"] is True
    assert validation["errors"] == []
    assert validation["warnings"] == []


def test_validate_warns_for_dimensions_opacity_and_black(tmp_path):
    wrong_size = write_png(tmp_path / "big.png", width=32, height=32)
    validation = validate_artwork(wrong_size)
    assert validation["ok"] is True
    assert any("16x16" in warning for warning in validation["warnings"])

    opaque = write_png(tmp_path / "opaque.png", color_type=2)
    validation = validate_artwork(opaque)
    assert validation["ok"] is True
    assert any("transparent" in warning for warning in validation["warnings"])

    black = write_png(tmp_path / "black.png", background=(0, 0, 0, 255), fg=(0, 0, 0, 255))
    validation = validate_artwork(black)
    assert validation["ok"] is True
    assert any("black" in warning for warning in validation["warnings"])


def test_validate_rejects_invalid_and_unsupported_artwork(tmp_path):
    missing = validate_artwork(tmp_path / "missing.png")
    assert missing["ok"] is False and "does not exist" in missing["errors"][0]

    empty = tmp_path / "empty.png"
    empty.write_bytes(b"")
    assert validate_artwork(empty)["ok"] is False

    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"not a png")
    validation = validate_artwork(corrupt)
    assert validation["ok"] is False
    assert "signature" in validation["errors"][0]

    truncated = tmp_path / "truncated.png"
    truncated.write_bytes(write_png(tmp_path / "full.png").read_bytes()[:40])
    assert validate_artwork(truncated)["ok"] is False

    unsupported = tmp_path / "icon.bmp"
    unsupported.write_bytes(b"BM not supported")
    validation = validate_artwork(unsupported)
    assert validation["ok"] is False
    assert "unsupported" in validation["errors"][0]

    svg = tmp_path / "icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16"></svg>', encoding="utf-8")
    validation = validate_artwork(svg)
    assert validation["ok"] is True
    assert any("PNG" in warning for warning in validation["warnings"])

    gif = tmp_path / "icon.gif"
    gif.write_bytes(b"GIF89a" + struct.pack("<HH", 16, 16) + b"\x00" * 10)
    validation = validate_artwork(gif)
    assert validation["ok"] is True
    assert validation["width"] == 16 and validation["height"] == 16

    bad_gif = tmp_path / "bad.gif"
    bad_gif.write_bytes(b"not a gif")
    assert validate_artwork(bad_gif)["ok"] is False


def test_set_artwork_associates_playlist_and_tracks_and_refuses_overwrite(prepared_dir, tmp_path):
    icon1 = write_png(tmp_path / "input" / "icon1.png")
    icon2 = write_png(tmp_path / "input" / "icon2.png", fg=(40, 120, 255, 255))
    icon_bytes = icon1.read_bytes()

    playlist_entry = set_artwork(
        prepared_dir,
        icon1,
        playlist=True,
        source="user-provided test asset",
        license="CC0",
    )
    assert playlist_entry["target_id"] == "playlist"
    assert playlist_entry["artwork_file"] == "artwork/playlist.png"
    assert (prepared_dir / "artwork" / "playlist.png").read_bytes() == icon_bytes
    assert icon1.read_bytes() == icon_bytes

    track1 = set_artwork(prepared_dir, icon1, track="1")
    assert track1["target_id"] == "track-01"
    assert track1["artwork_file"] == "artwork/icons/01.png"
    assert track1["title"] == "Song One"

    track2 = set_artwork(prepared_dir, icon2, track="artist/two.mp3")
    assert track2["target_id"] == "track-02"
    assert track2["artwork_file"] == "artwork/icons/02.png"
    assert track2["source_relative_path"] == "artist/two.mp3"

    manifest = json.loads((prepared_dir / "artwork" / "artwork.json").read_text(encoding="utf-8"))
    assert [item["target_id"] for item in manifest["artwork"]] == ["playlist", "track-01", "track-02"]
    assert (prepared_dir / "artwork" / "artwork.csv").is_file()
    csv_text = (prepared_dir / "artwork" / "artwork.csv").read_text(encoding="utf-8")
    assert "playlist" in csv_text and "track-01" in csv_text

    with pytest.raises(FileExistsError):
        set_artwork(prepared_dir, icon2, track="1")
    assert (prepared_dir / "artwork" / "icons" / "01.png").read_bytes() == icon_bytes

    replaced = set_artwork(prepared_dir, icon2, track="1", force=True)
    assert replaced["target_id"] == "track-01"
    assert (prepared_dir / "artwork" / "icons" / "01.png").read_bytes() == icon2.read_bytes()
    manifest = json.loads((prepared_dir / "artwork" / "artwork.json").read_text(encoding="utf-8"))
    assert len(manifest["artwork"]) == 3

    status = artwork_status(prepared_dir)
    assert status["complete"] is True
    assert status["required"] == 3
    assert status["associated_count"] == 3
    assert status["missing"] == []
    assert status["invalid"] == []


def test_set_artwork_rejects_invalid_and_missing_targets_and_reports_missing(prepared_dir, tmp_path):
    bad = tmp_path / "bad.png"
    bad.write_bytes(b"not an image")
    with pytest.raises(ArtworkError):
        set_artwork(prepared_dir, bad, playlist=True)

    valid = write_png(tmp_path / "valid.png")
    with pytest.raises(ArtworkError):
        set_artwork(prepared_dir, valid, track="99")

    status = artwork_status(prepared_dir)
    assert status["complete"] is False
    assert status["associated_count"] == 0
    assert status["missing"] == ["playlist", "track-01", "track-02"]

    set_artwork(prepared_dir, valid, playlist=True)
    status = artwork_status(prepared_dir)
    assert status["missing"] == ["track-01", "track-02"]
    assert status["associated_count"] == 1

    # Removing the copied image makes the association invalid.
    (prepared_dir / "artwork" / "playlist.png").unlink()
    status = artwork_status(prepared_dir)
    assert status["invalid"] == ["playlist"]


def test_artwork_requires_prepared_manifest(tmp_path):
    with pytest.raises(ArtworkError):
        artwork_status(tmp_path / "missing")
    image = write_png(tmp_path / "icon.png")
    with pytest.raises(ArtworkError):
        set_artwork(tmp_path / "missing", image, playlist=True)
