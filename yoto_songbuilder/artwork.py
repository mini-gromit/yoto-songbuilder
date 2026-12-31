"""Artwork validation and association for prepared Yoto playlists."""

from __future__ import annotations

import csv
import json
import os
import re
import shutil
import struct
import tempfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

from .playlist import normalize_playlist_path

ARTWORK_SCHEMA_VERSION = 1

SUPPORTED_EXTENSIONS = frozenset({".png", ".gif", ".jpg", ".jpeg", ".tif", ".tiff", ".svg"})

YOTO_ARTWORK_SPEC = {
    "recommended_format": "PNG",
    "recommended_width": 16,
    "recommended_height": 16,
    "transparent_background": True,
    "avoid_pure_black": True,
    "accepted_upload_formats": ["PNG", "GIF", "JPG", "TIF", "SVG"],
    "source": "https://support.yotoplay.com/en_gb/how-to-add-custom-icons-to-your-yoto-cards-B1MhdKjQGg",
    "verified_date": "2026-12-31",
    "notes": (
        "Official Yoto support article (last updated 2026-07-20) states icons may be "
        "PNG, GIF, JPG, TIF or SVG; for best results use a 16x16 PNG with a transparent "
        "background and avoid pure black, which does not show on the display."
    ),
}

ARTWORK_CSV_COLUMNS = [
    "target",
    "target_id",
    "track_order",
    "source_relative_path",
    "title",
    "artist",
    "artwork_file",
    "source",
    "license",
    "approval",
    "format",
    "width",
    "height",
    "has_transparency",
    "warnings",
    "errors",
]


class ArtworkError(RuntimeError):
    """Raised when artwork validation or association fails."""


def _now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _atomic_write(path: Path, write_callback) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            write_callback(handle)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def _decode_png_pixels(width: int, height: int, color_type: int, idat: bytes) -> list[tuple[int, int, int, int]]:
    channels_map = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}
    channels = channels_map[color_type]
    raw = zlib.decompress(idat)
    stride = width * channels
    if len(raw) < height * (stride + 1):
        raise ValueError("PNG pixel data is truncated")
    rows: list[bytearray] = []
    offset = 0
    previous = bytearray(stride)
    for _ in range(height):
        filter_type = raw[offset]
        offset += 1
        scanline = bytearray(raw[offset : offset + stride])
        offset += stride
        recon = bytearray(stride)
        for x in range(stride):
            left = recon[x - channels] if x >= channels else 0
            up = previous[x]
            up_left = previous[x - channels] if x >= channels else 0
            value = scanline[x]
            if filter_type == 0:
                recon[x] = value
            elif filter_type == 1:
                recon[x] = (value + left) & 0xFF
            elif filter_type == 2:
                recon[x] = (value + up) & 0xFF
            elif filter_type == 3:
                recon[x] = (value + ((left + up) // 2)) & 0xFF
            elif filter_type == 4:
                p = left + up - up_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - up_left)
                predictor = left if pa <= pb and pa <= pc else (up if pb <= pc else up_left)
                recon[x] = (value + predictor) & 0xFF
            else:
                raise ValueError(f"Unsupported PNG filter type {filter_type}")
        rows.append(recon)
        previous = recon

    pixels: list[tuple[int, int, int, int]] = []
    for row in rows:
        for x in range(width):
            chunk = row[x * channels : (x + 1) * channels]
            if color_type == 6:
                pixels.append((chunk[0], chunk[1], chunk[2], chunk[3]))
            elif color_type == 2:
                pixels.append((chunk[0], chunk[1], chunk[2], 255))
            elif color_type == 0:
                pixels.append((chunk[0], chunk[0], chunk[0], 255))
            elif color_type == 4:
                pixels.append((chunk[0], chunk[0], chunk[0], chunk[1]))
            else:
                pixels.append((0, 0, 0, 255))
    return pixels


def _validate_png(data: bytes) -> dict:
    errors: list[str] = []
    warnings: list[str] = []
    width = height = None
    bit_depth = color_type = interlace = None
    has_transparency = False
    idat_parts: list[bytes] = []

    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return {
            "format": "png",
            "width": None,
            "height": None,
            "has_transparency": False,
            "errors": ["invalid PNG signature"],
            "warnings": [],
        }
    offset = 8
    seen_iend = False
    while offset + 8 <= len(data):
        length, chunk_type = struct.unpack(">I4s", data[offset : offset + 8])
        offset += 8
        if offset + length + 4 > len(data):
            errors.append(f"truncated PNG chunk {chunk_type.decode('ascii', 'replace')}")
            break
        chunk_data = data[offset : offset + length]
        expected_crc = struct.unpack(">I", data[offset + length : offset + length + 4])[0]
        actual_crc = zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if actual_crc != expected_crc:
            errors.append(f"PNG CRC mismatch in chunk {chunk_type.decode('ascii', 'replace')}")
        offset += length + 4
        if chunk_type == b"IHDR" and length == 13:
            width, height, bit_depth, color_type, _, _, interlace = struct.unpack(
                ">IIBBBBB", chunk_data
            )
        elif chunk_type == b"tRNS":
            has_transparency = True
        elif chunk_type == b"IDAT":
            idat_parts.append(chunk_data)
        elif chunk_type == b"IEND":
            seen_iend = True
            break

    if not seen_iend:
        errors.append("truncated PNG: missing IEND chunk")
    if not idat_parts:
        errors.append("PNG has no IDAT pixel data")
    if width is None or height is None:
        errors.append("PNG has no valid IHDR header")
    else:
        if width != 16 or height != 16:
            warnings.append(f"dimensions are {width}x{height}; 16x16 is recommended")
        if color_type in (4, 6):
            has_transparency = True
        if color_type not in (0, 2, 3, 4, 6):
            errors.append(f"unsupported PNG color type {color_type}")
        if not errors and idat_parts and bit_depth == 8 and interlace == 0 and color_type in (0, 2, 4, 6):
            try:
                pixels = _decode_png_pixels(width, height, color_type, b"".join(idat_parts))
            except (ValueError, zlib.error, IndexError) as exc:
                errors.append(f"failed to decode PNG pixels: {exc}")
            else:
                opaque = [p for p in pixels if p[3] > 0]
                if not opaque:
                    warnings.append("image is fully transparent")
                elif not any(p[3] == 0 for p in pixels):
                    warnings.append(
                        "no transparent pixels detected; transparent background is recommended"
                    )
                black_count = sum(1 for r, g, b, a in opaque if r == 0 and g == 0 and b == 0)
                if black_count:
                    warnings.append(
                        f"{black_count} pure black pixel(s) detected; avoid pure black on Yoto display"
                    )
        elif color_type == 3 and not has_transparency:
            warnings.append("no transparency detected; transparent background is recommended")
    return {
        "format": "png",
        "width": width,
        "height": height,
        "has_transparency": has_transparency,
        "errors": errors,
        "warnings": warnings,
    }


def validate_artwork(path: Path | str) -> dict:
    """Validate an artwork file against current Yoto icon guidance."""
    image = Path(path)
    result = {
        "path": str(image),
        "exists": image.is_file(),
        "size_bytes": None,
        "format": None,
        "width": None,
        "height": None,
        "has_transparency": False,
        "errors": [],
        "warnings": [],
        "ok": False,
    }
    if not image.is_file():
        result["errors"].append(f"artwork file does not exist: {image}")
        return result
    result["size_bytes"] = image.stat().st_size
    if result["size_bytes"] == 0:
        result["errors"].append("artwork file is empty")
        return result

    extension = image.suffix.casefold()
    if extension not in SUPPORTED_EXTENSIONS:
        result["errors"].append(
            f"unsupported artwork format {extension or '(none)'}; Yoto accepts PNG, GIF, JPG, TIF or SVG"
        )
        return result

    try:
        data = image.read_bytes()
    except OSError as exc:
        result["errors"].append(f"could not read artwork: {exc}")
        return result

    if extension == ".png":
        details = _validate_png(data)
        result.update(details)
    elif extension == ".gif":
        if not data.startswith((b"GIF87a", b"GIF89a")):
            result["errors"].append("invalid GIF signature")
        elif len(data) >= 10:
            result["format"] = "gif"
            result["width"], result["height"] = struct.unpack("<HH", data[6:10])
    elif extension in (".jpg", ".jpeg"):
        if not data.startswith(b"\xff\xd8\xff"):
            result["errors"].append("invalid JPEG signature")
        else:
            result["format"] = "jpeg"
    elif extension in (".tif", ".tiff"):
        if not data.startswith((b"II*\x00", b"MM\x00*")):
            result["errors"].append("invalid TIFF signature")
        else:
            result["format"] = "tiff"
    elif extension == ".svg":
        if b"<svg" not in data[:4096].lower():
            result["errors"].append("invalid SVG: no <svg> element found")
        else:
            result["format"] = "svg"

    if result["format"] and result["format"] != "png":
        if result["width"] and result["height"]:
            if result["width"] != 16 or result["height"] != 16:
                result["warnings"].append(
                    f"dimensions are {result['width']}x{result['height']}; 16x16 is recommended"
                )
        result["warnings"].append(
            f"{extension} can be uploaded, but a 16x16 PNG with transparent background is recommended"
        )
        if result["format"] not in ("gif",):
            result["warnings"].append("transparency cannot be verified automatically for this format")
    elif result["format"] is None:
        result["format"] = extension.lstrip(".")

    result["ok"] = not result["errors"]
    return result


def _prepared_manifest(prepared_dir: Path) -> dict:
    manifest_path = prepared_dir / "preparation.json"
    if not manifest_path.is_file():
        raise ArtworkError(
            f"Prepared manifest not found: {manifest_path}. Run `prepare` first."
        )
    try:
        with manifest_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtworkError(f"Could not read prepared manifest: {exc}") from exc
    if not isinstance(data, dict) or "items" not in data:
        raise ArtworkError(f"Invalid prepared manifest: {manifest_path}")
    return data


def _artwork_manifest_paths(prepared_dir: Path) -> tuple[Path, Path]:
    base = prepared_dir / "artwork"
    return base / "artwork.json", base / "artwork.csv"


def _load_artwork_manifest(prepared_dir: Path) -> dict:
    json_path, _ = _artwork_manifest_paths(prepared_dir)
    if not json_path.exists():
        return {
            "schema_version": ARTWORK_SCHEMA_VERSION,
            "generated_at": _now_iso(),
            "prepared_dir": str(prepared_dir),
            "yoto_artwork_spec": YOTO_ARTWORK_SPEC,
            "artwork": [],
        }
    try:
        with json_path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ArtworkError(f"Could not read artwork manifest: {exc}") from exc
    data.setdefault("artwork", [])
    return data


def _write_artwork_manifest(prepared_dir: Path, manifest: dict) -> tuple[Path, Path]:
    json_path, csv_path = _artwork_manifest_paths(prepared_dir)
    manifest["generated_at"] = _now_iso()

    def write_json(handle) -> None:
        json.dump(manifest, handle, indent=2, ensure_ascii=False)
        handle.write("\n")

    def write_csv(handle) -> None:
        writer = csv.DictWriter(handle, fieldnames=ARTWORK_CSV_COLUMNS)
        writer.writeheader()
        for entry in manifest.get("artwork", []):
            validation = entry.get("validation") or {}
            row = {
                "target": entry.get("target"),
                "target_id": entry.get("target_id"),
                "track_order": entry.get("track_order"),
                "source_relative_path": entry.get("source_relative_path"),
                "title": entry.get("title"),
                "artist": entry.get("artist"),
                "artwork_file": entry.get("artwork_file"),
                "source": entry.get("source"),
                "license": entry.get("license"),
                "approval": entry.get("approval"),
                "format": validation.get("format"),
                "width": validation.get("width"),
                "height": validation.get("height"),
                "has_transparency": (
                    "true"
                    if validation.get("has_transparency")
                    else "false"
                    if validation.get("has_transparency") is False
                    else ""
                ),
                "warnings": " | ".join(validation.get("warnings") or []),
                "errors": " | ".join(validation.get("errors") or []),
            }
            writer.writerow({key: "" if value is None else value for key, value in row.items()})

    _atomic_write(json_path, write_json)
    _atomic_write(csv_path, write_csv)
    return json_path, csv_path


def _resolve_target(prepared: dict, playlist: bool, track: str | None) -> dict:
    if playlist:
        return {
            "target": "playlist",
            "target_id": "playlist",
            "track_order": None,
            "source_relative_path": None,
            "title": None,
            "artist": None,
        }
    if track is None:
        raise ArtworkError("Specify --playlist or --track")
    items = prepared.get("items", [])
    normalized = normalize_playlist_path(str(track)).casefold()
    match = None
    if normalized.isdigit():
        order = int(normalized)
        match = next((item for item in items if item.get("order") == order), None)
    if match is None:
        match = next(
            (
                item
                for item in items
                if str(item.get("source_relative_path", "")).casefold() == normalized
            ),
            None,
        )
    if match is None:
        raise ArtworkError(f"Track not found in prepared playlist: {track}")
    return {
        "target": "track",
        "target_id": f"track-{int(match['order']):02d}",
        "track_order": int(match["order"]),
        "source_relative_path": match.get("source_relative_path"),
        "title": match.get("title"),
        "artist": match.get("artist"),
    }


def set_artwork(
    prepared_dir: Path | str,
    image_path: Path | str,
    *,
    playlist: bool = False,
    track: str | None = None,
    source: str | None = None,
    license: str | None = None,
    force: bool = False,
) -> dict:
    """Copy validated user-provided artwork into a prepared collection and record it."""
    prepared_root = Path(prepared_dir).expanduser().resolve()
    prepared = _prepared_manifest(prepared_root)
    target = _resolve_target(prepared, playlist, track)
    image = Path(image_path).expanduser()
    validation = validate_artwork(image)
    if not validation["ok"]:
        raise ArtworkError(
            "Artwork failed validation: " + "; ".join(validation["errors"])
        )

    extension = image.suffix.casefold()
    if target["target"] == "playlist":
        destination_rel = f"artwork/playlist{extension}"
    else:
        destination_rel = f"artwork/icons/{target['track_order']:02d}{extension}"
    destination = prepared_root / destination_rel

    manifest = _load_artwork_manifest(prepared_root)
    existing = next(
        (entry for entry in manifest["artwork"] if entry.get("target_id") == target["target_id"]),
        None,
    )
    if existing and not force:
        raise FileExistsError(
            f"Artwork already associated with {target['target_id']} "
            f"({existing.get('artwork_file')}); use --force to replace"
        )
    if destination.exists() and not force:
        raise FileExistsError(
            f"Artwork destination already exists (refusing to overwrite): {destination_rel}"
        )

    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        prefix=f".{destination.stem}-", suffix=destination.suffix, dir=str(destination.parent)
    )
    os.close(fd)
    try:
        shutil.copyfile(image, temp_name)
        os.replace(temp_name, destination)
        temp_name = None
    finally:
        if temp_name is not None:
            try:
                os.unlink(temp_name)
            except OSError:
                pass

    if existing and existing.get("artwork_file") and existing["artwork_file"] != destination_rel:
        old_path = prepared_root / existing["artwork_file"]
        try:
            old_path.unlink()
        except OSError:
            pass

    entry = {
        **target,
        "artwork_file": destination_rel,
        "source": source or "user-provided",
        "license": license or "unspecified",
        "approval": "user_associated",
        "validation": validation,
    }
    manifest["artwork"] = [
        item for item in manifest["artwork"] if item.get("target_id") != target["target_id"]
    ] + [entry]
    manifest["artwork"].sort(
        key=lambda item: (
            0 if item.get("target") == "playlist" else 1,
            item.get("track_order") or 0,
            item.get("target_id") or "",
        )
    )
    manifest["prepared_dir"] = str(prepared_root)
    manifest["yoto_artwork_spec"] = YOTO_ARTWORK_SPEC
    manifest["schema_version"] = ARTWORK_SCHEMA_VERSION
    _write_artwork_manifest(prepared_root, manifest)
    return entry


def artwork_status(prepared_dir: Path | str) -> dict:
    """Report artwork association status for a prepared collection."""
    prepared_root = Path(prepared_dir).expanduser().resolve()
    prepared = _prepared_manifest(prepared_root)
    manifest = _load_artwork_manifest(prepared_root)
    by_target = {entry.get("target_id"): entry for entry in manifest.get("artwork", [])}

    targets = [
        {
            "target": "playlist",
            "target_id": "playlist",
            "track_order": None,
            "title": "Playlist artwork",
            "artist": None,
            "source_relative_path": None,
        }
    ]
    for item in prepared.get("items", []):
        targets.append(
            {
                "target": "track",
                "target_id": f"track-{int(item['order']):02d}",
                "track_order": int(item["order"]),
                "title": item.get("title"),
                "artist": item.get("artist"),
                "source_relative_path": item.get("source_relative_path"),
            }
        )

    records: list[dict] = []
    for target in targets:
        entry = by_target.get(target["target_id"])
        if not entry:
            records.append({**target, "state": "missing", "artwork_file": None})
            continue
        artwork_path = prepared_root / entry.get("artwork_file", "")
        validation = validate_artwork(artwork_path)
        records.append(
            {
                **target,
                "state": "associated" if validation["ok"] else "invalid",
                "artwork_file": entry.get("artwork_file"),
                "source": entry.get("source"),
                "license": entry.get("license"),
                "approval": entry.get("approval"),
                "warnings": validation.get("warnings", []),
                "errors": validation.get("errors", []),
            }
        )

    missing = [record["target_id"] for record in records if record["state"] == "missing"]
    invalid = [record["target_id"] for record in records if record["state"] == "invalid"]
    associated = [record["target_id"] for record in records if record["state"] == "associated"]
    return {
        "prepared_dir": str(prepared_root),
        "required": len(records),
        "associated_count": len(associated),
        "missing": missing,
        "invalid": invalid,
        "complete": not missing and not invalid,
        "records": records,
        "yoto_artwork_spec": YOTO_ARTWORK_SPEC,
    }
