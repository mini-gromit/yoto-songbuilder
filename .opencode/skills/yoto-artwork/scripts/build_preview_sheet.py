#!/usr/bin/env python3
"""Build a labeled preview sheet: enlarged nearest-neighbour icons + native previews."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Pillow is required: pip install Pillow") from exc


def _font(size: int):
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def _checker(w: int, h: int, cell: int = 8, a=(58, 62, 74), b=(78, 82, 96)):
    img = Image.new("RGBA", (w, h), a + (255,))
    d = ImageDraw.Draw(img)
    for y in range(0, h, cell):
        for x in range(0, w, cell):
            if ((x // cell) + (y // cell)) % 2:
                d.rectangle([x, y, x + cell - 1, y + cell - 1], fill=b + (255,))
    return img


def build_sheet(
    icon_paths: list[Path],
    output: Path,
    *,
    title: str = "Artwork preview - enlarged nearest-neighbour + native 16x16 on dark/light",
    scale: int = 8,
    cols: int = 4,
    labels: list[str] | None = None,
) -> Path:
    if not icon_paths:
        raise ValueError("No icon paths supplied")
    font_small = _font(11)
    font_tiny = _font(9)
    font_title = _font(18)
    enlarged = 16 * scale
    cell_w = max(enlarged + 28, 190)
    cell_h = enlarged + 92
    rows = (len(icon_paths) + cols - 1) // cols
    sheet = Image.new(
        "RGBA",
        (cols * cell_w + 24, 58 + rows * cell_h + 16),
        (24, 26, 34, 255),
    )
    draw = ImageDraw.Draw(sheet)
    draw.text((16, 12), title, font=font_title, fill=(240, 240, 245, 255))
    for idx, path in enumerate(icon_paths):
        im = Image.open(path).convert("RGBA")
        col = idx % cols
        row = idx // cols
        x0 = 12 + col * cell_w
        y0 = 52 + row * cell_h
        big = im.resize((enlarged, enlarged), Image.Resampling.NEAREST)
        bg = _checker(enlarged, enlarged, cell=max(4, scale))
        bg.alpha_composite(big)
        sheet.alpha_composite(bg, (x0, y0))
        native = im.resize((16, 16), Image.Resampling.NEAREST)
        for j, (bglabel, color) in enumerate((("dark", (18, 18, 24, 255)), ("light", (236, 232, 220, 255)))):
            box = Image.new("RGBA", (24, 24), color)
            box.alpha_composite(native, (4, 4))
            sheet.alpha_composite(box, (x0 + j * 32, y0 + enlarged + 8))
        label = labels[idx] if labels and idx < len(labels) else path.stem
        draw.text((x0 + 78, y0 + enlarged + 8), label[:30], font=font_small, fill=(238, 238, 244, 255))
        draw.text((x0 + 78, y0 + enlarged + 24), f"{im.width}x{im.height} {im.mode}", font=font_tiny, fill=(175, 180, 195, 255))
        draw.text((x0 + 78, y0 + enlarged + 38), path.name[:30], font=font_tiny, fill=(150, 155, 170, 255))
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.convert("RGB").save(output)
    return output


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", default=None, help="Directory of icon PNGs")
    parser.add_argument("--input", action="append", default=[], help="Explicit icon path (repeatable)")
    parser.add_argument("--output", required=True, help="Output preview PNG")
    parser.add_argument("--title", default="Artwork preview - enlarged nearest-neighbour + native 16x16 on dark/light")
    parser.add_argument("--scale", type=int, default=8)
    parser.add_argument("--cols", type=int, default=4)
    args = parser.parse_args(argv)
    paths = [Path(p) for p in args.input]
    if args.input_dir:
        paths.extend(sorted(Path(args.input_dir).glob("*.png")))
    if not paths:
        print("Error: no input icons found", file=sys.stderr)
        return 2
    try:
        result = build_sheet(paths, Path(args.output), title=args.title, scale=args.scale, cols=args.cols)
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    print(f"Wrote {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
