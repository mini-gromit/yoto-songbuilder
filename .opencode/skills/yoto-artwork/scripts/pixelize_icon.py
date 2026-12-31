#!/usr/bin/env python3
"""Convert high-resolution generated artwork into a clean 16x16 palette-locked icon.

Requires Pillow (PIL). This script is part of the optional artwork workflow; the
core yoto_songbuilder CLI remains standard-library only.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import deque
from pathlib import Path

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover - environment guidance
    raise SystemExit("Pillow is required: pip install Pillow") from exc


NAMED_COLORS = {
    "magenta": (255, 0, 255),
    "green": (0, 255, 0),
    "cyan": (0, 255, 255),
    "white": (255, 255, 255),
    "gray": (128, 128, 128),
}


def parse_color(value: str) -> tuple[int, int, int]:
    text = value.strip().lower()
    if text in NAMED_COLORS:
        return NAMED_COLORS[text]
    if text.startswith("#"):
        text = text[1:]
    if len(text) == 3:
        text = "".join(c * 2 for c in text)
    if len(text) != 6:
        raise ValueError(f"Unsupported color: {value}")
    return tuple(int(text[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def load_palette(path: Path) -> list[tuple[int, int, int]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    raw_colors = data.get("colors", data) if isinstance(data, dict) else data
    palette: list[tuple[int, int, int]] = []
    for item in raw_colors:
        hex_value = item.get("hex") if isinstance(item, dict) else item
        if not isinstance(hex_value, str):
            raise ValueError(f"Invalid palette entry: {item!r}")
        palette.append(parse_color(hex_value))
    if not palette:
        raise ValueError("Palette is empty")
    return palette


def color_distance(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    # Redmean-weighted RGB distance approximates human perception adequately.
    rmean = (a[0] + b[0]) / 2
    dr, dg, db = a[0] - b[0], a[1] - b[1], a[2] - b[2]
    return ((2 + rmean / 256) * dr * dr + 4 * dg * dg + (2 + (255 - rmean) / 256) * db * db) ** 0.5


def nearest_palette_color(rgb: tuple[int, int, int], palette: list[tuple[int, int, int]]) -> tuple[int, int, int]:
    return min(palette, key=lambda candidate: color_distance(rgb, candidate))


def sample_background(im: Image.Image) -> tuple[int, int, int]:
    rgb = im.convert("RGB")
    w, h = rgb.size
    patch = max(1, min(w, h) // 32)
    samples = []
    for box in ((0, 0, patch, patch), (w - patch, 0, w, patch), (0, h - patch, patch, h), (w - patch, h - patch, w, h)):
        region = rgb.crop(box)
        pixels = list(region.get_flattened_data()) if hasattr(region, "get_flattened_data") else list(region.getdata())
        samples.extend(pixels)
    # Median per channel is robust against small corner artifacts.
    channels = [sorted(p[i] for p in samples)[len(samples) // 2] for i in range(3)]
    return tuple(channels)  # type: ignore[return-value]


def border_flood_mask(
    image: Image.Image,
    background: tuple[int, int, int],
    tolerance: float,
) -> list[bool]:
    """Return per-pixel background mask for pixels connected to the border."""
    rgb = image.convert("RGB")
    w, h = rgb.size
    pixels = list(rgb.get_flattened_data()) if hasattr(rgb, "get_flattened_data") else list(rgb.getdata())
    mask = [False] * (w * h)
    queue: deque[tuple[int, int]] = deque()

    def near_bg(x: int, y: int) -> bool:
        return color_distance(pixels[y * w + x], background) <= tolerance

    for x in range(w):
        for y in (0, h - 1):
            if near_bg(x, y) and not mask[y * w + x]:
                mask[y * w + x] = True
                queue.append((x, y))
    for y in range(h):
        for x in (0, w - 1):
            if near_bg(x, y) and not mask[y * w + x]:
                mask[y * w + x] = True
                queue.append((x, y))

    while queue:
        x, y = queue.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if 0 <= nx < w and 0 <= ny < h:
                idx = ny * w + nx
                if not mask[idx] and near_bg(nx, ny):
                    mask[idx] = True
                    queue.append((nx, ny))
    return mask


def pixelize(
    source: Path,
    destination: Path,
    palette: list[tuple[int, int, int]],
    *,
    background: str = "auto",
    tolerance: float = 70.0,
    grid: int = 16,
    inner_size: int = 14,
    work_size: int = 256,
) -> dict:
    original = Image.open(source)
    original.load()
    source_rgb = original.convert("RGB")
    has_source_alpha = "A" in original.convert("RGBA").getbands() and original.convert("RGBA").getchannel("A").getextrema()[0] < 255

    keep_alpha = background.strip().lower() == "none"
    if keep_alpha and has_source_alpha:
        work = original.convert("RGBA").resize((work_size, work_size), Image.Resampling.LANCZOS)
        alpha = work.getchannel("A")
        # Crop to alpha bounding box.
        bbox = alpha.point(lambda a: 255 if a > 32 else 0).getbbox()
        if not bbox:
            raise ValueError("Source image has no visible pixels")
        work_rgb = work.convert("RGB").crop(bbox)
        work_alpha = alpha.crop(bbox)
        work = Image.merge("RGBA", (*work_rgb.split(), work_alpha))
    else:
        if background.strip().lower() == "auto" or keep_alpha:
            bg_color = sample_background(original)
        else:
            bg_color = parse_color(background)
        work = source_rgb.resize((work_size, work_size), Image.Resampling.LANCZOS)
        mask = border_flood_mask(work, bg_color, tolerance * 0.8)
        w, h = work.size
        xs = [i % w for i, val in enumerate(mask) if not val]
        ys = [i // w for i, val in enumerate(mask) if not val]
        if not xs:
            raise ValueError("No foreground found after background removal")
        pad = max(1, work_size // 128)
        bbox = (max(0, min(xs) - pad), max(0, min(ys) - pad), min(w, max(xs) + pad + 1), min(h, max(ys) + pad + 1))
        cropped = work.crop(bbox)
        # Keep the original background color inside the crop; it will be removed again on the final grid.
        work = Image.new("RGB", (grid, grid), bg_color)
        target = inner_size
        scale = min(target / cropped.width, target / cropped.height)
        resized_w = max(1, min(target, int(round(cropped.width * scale))))
        resized_h = max(1, min(target, int(round(cropped.height * scale))))
        resized = cropped.resize((resized_w, resized_h), Image.Resampling.BOX)
        offset = ((grid - resized_w) // 2, (grid - resized_h) // 2)
        work.paste(resized, offset)

        if has_source_alpha and background.strip().lower() == "auto":
            # Generated source may already contain transparency; honor it when corners are transparent.
            pass

        # Remove background cells connected to the border on the final pixel grid.
        final_mask = border_flood_mask(work, bg_color, tolerance)
        pixels = list(work.convert("RGB").get_flattened_data()) if hasattr(work, "get_flattened_data") else list(work.convert("RGB").getdata())
        rgba = Image.new("RGBA", (grid, grid), (0, 0, 0, 0))
        out_pixels = []
        for idx, rgb in enumerate(pixels):
            if final_mask[idx]:
                out_pixels.append((0, 0, 0, 0))
            else:
                mapped = nearest_palette_color(rgb, palette)
                out_pixels.append((*mapped, 255))
        rgba.putdata(out_pixels)
        used = sorted({p[:3] for p in out_pixels if p[3] == 255})
        destination.parent.mkdir(parents=True, exist_ok=True)
        rgba.save(destination, format="PNG", optimize=True)
        return {
            "source": str(source),
            "destination": str(destination),
            "grid": grid,
            "background_color": "#%02x%02x%02x" % bg_color,
            "opaque_pixels": sum(1 for p in out_pixels if p[3] == 255),
            "transparent_pixels": sum(1 for p in out_pixels if p[3] == 0),
            "palette_colors_used": len(used),
            "colors": ["#%02x%02x%02x" % c for c in used],
        }

    # Alpha-preserving path (background none with existing alpha)
    rgba_src = work.convert("RGBA")
    bbox = rgba_src.getbbox()
    if not bbox:
        raise ValueError("Source image has no visible pixels")
    cropped = rgba_src.crop(bbox)
    canvas = Image.new("RGBA", (grid, grid), (0, 0, 0, 0))
    scale = min(inner_size / cropped.width, inner_size / cropped.height)
    rw = max(1, min(inner_size, int(round(cropped.width * scale))))
    rh = max(1, min(inner_size, int(round(cropped.height * scale))))
    resized = cropped.resize((rw, rh), Image.Resampling.BOX)
    canvas.alpha_composite(resized, ((grid - rw) // 2, (grid - rh) // 2))
    pixels = list(canvas.get_flattened_data()) if hasattr(canvas, "get_flattened_data") else list(canvas.getdata())
    out_pixels = []
    for r, g, b, a in pixels:
        if a < 128:
            out_pixels.append((0, 0, 0, 0))
        else:
            mapped = nearest_palette_color((r, g, b), palette)
            out_pixels.append((*mapped, 255))
    result = Image.new("RGBA", (grid, grid))
    result.putdata(out_pixels)
    destination.parent.mkdir(parents=True, exist_ok=True)
    result.save(destination, format="PNG", optimize=True)
    used = sorted({p[:3] for p in out_pixels if p[3] == 255})
    return {
        "source": str(source),
        "destination": str(destination),
        "grid": grid,
        "background_color": None,
        "opaque_pixels": sum(1 for p in out_pixels if p[3] == 255),
        "transparent_pixels": sum(1 for p in out_pixels if p[3] == 0),
        "palette_colors_used": len(used),
        "colors": ["#%02x%02x%02x" % c for c in used],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="High-resolution source image")
    parser.add_argument("--output", required=True, help="Destination 16x16 RGBA PNG")
    parser.add_argument("--palette", required=True, help="Palette JSON file")
    parser.add_argument("--background", default="auto", help="auto, none, magenta, green, or #rrggbb")
    parser.add_argument("--tolerance", type=float, default=70.0, help="Background color tolerance")
    parser.add_argument("--grid", type=int, default=16, help="Target pixel grid size (default 16)")
    parser.add_argument("--inner-size", type=int, default=14, help="Subject fit size inside grid (default 14)")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        palette = load_palette(Path(args.palette))
        result = pixelize(
            Path(args.input),
            Path(args.output),
            palette,
            background=args.background,
            tolerance=args.tolerance,
            grid=args.grid,
            inner_size=args.inner_size,
        )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Wrote {result['destination']} ({result['grid']}x{result['grid']}, "
            f"{result['opaque_pixels']} opaque, {result['transparent_pixels']} transparent, "
            f"{result['palette_colors_used']} palette colors)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
