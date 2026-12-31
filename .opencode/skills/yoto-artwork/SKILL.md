---
name: yoto-artwork
description: Inspect and validate user-provided Yoto artwork, split supplied sprite sheets into 16x16 icons, and associate validated icons with a prepared playlist.
---

# Yoto Artwork Skill

Workflow for using existing or user-provided Yoto artwork. AI image generation and
icon creation are out of scope for this project; do not invent or fabricate artwork.

## Input and Reference Rules

- Reference folders (`C:\Users\Noah\Documents\Soulseek Downloads\icons` and its
  `animated` subfolder) and user-provided input (`C:\yoto-songbuilder\icons`) are
  strictly read-only. Never write, rename, move, or delete there.
- Treat supplied sprite sheets/archives as the source of truth for the tracks they
  map to. Do not alter supplied art unless the user explicitly asks.
- Reference inspection can catalog format, dimensions, transparency, animation
  frame count/timing/loop, colors, and pure-black pixels; generated reports and
  preview sheets belong under ignored `output/artwork/`.

## Splitting Supplied Sprite Sheets

Use `scripts/split_sprite_sheet.py` (Pillow) for regular-grid sheets:

```powershell
python .opencode\skills\yoto-artwork\scripts\split_sprite_sheet.py `
  --input icons\yoto_49_sprite_sheet_112x112.png `
  --output-dir output\artwork\provided_split\icons `
  --cols 7 --rows 7 --cell-size 16 `
  --report output\artwork\provided_split\split_report.json
```

- Verify split cells are pixel-identical to any supplied individual-icon archive.
- Respect the supplied index/order mapping and keep excluded/reserved icons out of
  the prepared playlist (for example, icon 49 for the future seasonal card).
- Opaque full-bleed icons are valid upload PNGs; record the transparency warning
  rather than modifying supplied artwork.
- Use `scripts/build_preview_sheet.py` to create a labeled review sheet with
  nearest-neighbor enlargements and native-size previews on dark/light backgrounds:

```powershell
python .opencode\skills\yoto-artwork\scripts\build_preview_sheet.py `
  --input-dir output\artwork\provided_split\icons `
  --output output\artwork\provided_split\preview_sheet.png --scale 5 --cols 7
```

## Validation

- Run `python -m yoto_songbuilder artwork validate <file>` on every icon.
- Confirm 16x16 dimensions, supported format, readable file integrity, transparency
  status, and absence of pure black pixels; review warnings explicitly.
- Report exact counts, formats, colors, and any warnings in the artwork report.

## Association

Use the existing CLI with the finalized playlist/preparation manifest as the track
order source of truth:

```powershell
python -m yoto_songbuilder artwork set --prepared-dir output\prepared --track 1 --image output\artwork\provided_split\icons\01.png --source "User-provided sprite sheet" --license "User-provided; personal family use"
python -m yoto_songbuilder artwork status --prepared-dir output\prepared
```

- `artwork set` validates, copies into `output\prepared\artwork\`, and records
  source/license/validation in `artwork.json` and `artwork.csv`.
- Never overwrite an existing association without explicit `--force`.
- Playlist cover artwork and track icons are separate targets; if cover art is not
  supplied, report it as missing rather than reusing an unrelated track icon.
- Keep generated assets and artwork binaries under ignored `output/`; never commit
  them to Git, and never claim artwork was AI-generated unless it actually was.
