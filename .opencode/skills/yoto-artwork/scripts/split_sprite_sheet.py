#!/usr/bin/env python3
"""Split a regular grid sprite sheet into numbered individual PNG icons.

Requires Pillow (PIL). Useful when a user supplies a ready-made 7x7 (or other
rectangular) contact/sprite sheet instead of individual icons.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError as exc:  # pragma: no cover
    raise SystemExit("Pillow is required: pip install Pillow") from exc


def split_sheet(
    input_path: Path,
    output_dir: Path,
    *,
    cols: int,
    rows: int,
    cell_size: int | None = None,
    start_index: int = 1,
    zero_pad: int = 2,
) -> dict:
    image = Image.open(input_path)
    image.load()
    if cell_size is None:
        if image.width % cols or image.height % rows:
            raise ValueError(
                f"Image size {image.width}x{image.height} is not divisible by {cols}x{rows}"
            )
        cell_w, cell_h = image.width // cols, image.height // rows
        if cell_w != cell_h:
            raise ValueError(f"Non-square cells: {cell_w}x{cell_h}; pass --cell-size explicitly")
        cell_size = cell_w
    expected_w, expected_h = cols * cell_size, rows * cell_size
    if (image.width, image.height) != (expected_w, expected_h):
        raise ValueError(
            f"Image is {image.width}x{image.height}; expected {expected_w}x{expected_h} "
            f"for {cols}x{rows} cells of {cell_size}px"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    written = []
    index = start_index
    for row in range(rows):
        for col in range(cols):
            cell = image.crop(
                (col * cell_size, row * cell_size, (col + 1) * cell_size, (row + 1) * cell_size)
            )
            # Preserve the sheet's mode; keep alpha when present.
            filename = f"{index:0{zero_pad}d}.png"
            destination = output_dir / filename
            cell.save(destination, format="PNG")
            written.append(
                {
                    "index": index,
                    "file": filename,
                    "row": row,
                    "col": col,
                    "width": cell.width,
                    "height": cell.height,
                    "mode": cell.mode,
                }
            )
            index += 1
    return {
        "source": str(input_path),
        "source_size": [image.width, image.height],
        "grid": [cols, rows],
        "cell_size": cell_size,
        "output_dir": str(output_dir),
        "count": len(written),
        "items": written,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, help="Sprite/contact sheet PNG")
    parser.add_argument("--output-dir", required=True, help="Directory for numbered PNG cells")
    parser.add_argument("--cols", type=int, default=7)
    parser.add_argument("--rows", type=int, default=7)
    parser.add_argument("--cell-size", type=int, default=None, help="Cell size in pixels (derived if omitted)")
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--zero-pad", type=int, default=2)
    parser.add_argument("--report", default=None, help="Optional JSON report path")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = split_sheet(
            Path(args.input),
            Path(args.output_dir),
            cols=args.cols,
            rows=args.rows,
            cell_size=args.cell_size,
            start_index=args.start_index,
            zero_pad=args.zero_pad,
        )
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if args.report:
        report_path = Path(args.report)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Split {result['source_size'][0]}x{result['source_size'][1]} sheet into "
            f"{result['count']} icons ({result['cell_size']}x{result['cell_size']}) in {result['output_dir']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
