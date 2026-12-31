---
name: yoto-artwork
description: Discover and analyze Yoto artwork references, establish a cohesive style guide, generate original 16x16 pixel artwork (static or selective animation), clean it to the pixel grid, validate it, and associate it with a prepared playlist.
---

# Yoto Artwork Skill

Reusable artwork workflow for Yoto Make Your Own cards. Project-specific rules and
style decisions live in `AGENTS.md` and `docs/artwork_style_guide.md`; this skill
holds the repeatable procedures and helper scripts.

## 1. Reference Discovery and Analysis

- Treat reference directories as strictly read-only; never write, rename, move, or
  delete there.
- Discover recursively, separating static icons from animated assets (for example
  `icons/` and `icons/animated/`).
- Catalog every image: relative path, format, mode, dimensions, byte size, frames,
  loop flag, per-frame durations, transparency counts, unique color count, pure-black
  pixel count, and dominant colors. Save `reference_catalog.json` and `.csv` under
  `output/artwork/reference_audit/`.
- Build contact sheets for human/style review using Pillow:
  - static: nearest-neighbor enlarged tiles on a checkerboard plus native-size
    previews on dark and light swatches;
  - animated: every frame of every GIF in a labeled strip with durations and total
    loop time.
- Evaluate references critically: note strongest silhouettes/palettes/compositions,
  useful animation techniques, and unsuitable traits (low contrast, dark-on-dark,
  non-16x16 sources, pure black pixels, noisy palettes). Do not assume every
  reference is suitable, and never copy/recolor/resize reference pixels.

## 2. Cohesive Art Direction

Create/refresh the project style guide (`docs/artwork_style_guide.md`) covering:
- Named visual direction and personality (family-friendly, warm, playful).
- Silhouette, composition, outline, shading, and pixel-cluster rules for 16x16.
- Master palette JSON (`docs/artwork_palette.json`) with named hex swatches and a
  ban on pure black; per-icon subsets of 5–10 swatches.
- Originality policy: interpret song mood/theme with original symbols; forbid
  copyrighted characters, album covers, artist likenesses, logos, and text.
- Static and selective-animation rules based on observed reference timing.
- Output workspace structure and validation/approval gates.

## 3. Prompt Engineering for Small-Format Pixel Art

- Check whether image generation is actually available in the environment before
  promising artwork. In this OpenCode environment the built-in image tool was
  available via Code Mode (`tools.generate_image`, provider model
  `opencode/muse-image-2.0`) with no external credential or paid service required.
  If unavailable, report the missing capability and stop before incurring costs.
- Generate high-resolution concept art (square, e.g. 1:1) that is easy to reduce:
  - one centered emblem filling the frame, bold chunky silhouette;
  - flat clean color blocks, 2–3 tone shading, crisp edges, no gradients/texture;
  - no text, logos, watermarks, copyrighted characters, likenesses, or covers;
  - explicit warm/cool palette description matching the master palette;
  - isolated on a flat solid chroma-key background (e.g. magenta `#ff00ff`) with no
    shadow/border when the subject does not use magenta. Ensure subject colors are
    distant from the key color.
- Prompt for readability at 16x16, not for fine illustration detail. Generate 3–5
  pilots across different themes first and stop for art-direction approval before
  bulk generation. Keep AI source images under `output/artwork/.../source/`.

## 4. User-Provided Sprite Sheets / Downsampling and Pixel-Grid Cleanup

If the user supplies a ready-made sprite/contact sheet in a regular grid, split it
read-only first instead of generating replacements:

```powershell
python .opencode\skills\yoto-artwork\scripts\split_sprite_sheet.py `
  --input icons\yoto_49_sprite_sheet_112x112.png `
  --output-dir output\artwork\provided_split\icons `
  --cols 7 --rows 7 --cell-size 16 --report output\artwork\provided_split\split_report.json
```

Verify split cells against any supplied individual-icon archive, validate every
icon, review a labeled preview sheet, and respect any explicit track mapping index.
Opaque full-bleed icons are valid upload PNGs; record the transparency warning
rather than altering supplied art unless asked.


Use `scripts/pixelize_icon.py` (Pillow) to turn high-res generated source art into
clean 16x16 RGBA icons on the master palette:

```powershell
python .opencode\skills\yoto-artwork\scripts\pixelize_icon.py `
  --input output\artwork\pilot\source\icon.png `
  --output output\artwork\pilot\icons\01_slug.png `
  --palette docs\artwork_palette.json `
  --background auto --tolerance 70 --inner-size 14 --grid 16
```

Procedure:
1. Remove the solid chroma-key/generated background from the border inward.
2. Crop to the subject, preserving aspect ratio, fit inside the 16x16 grid with a
   ~1 px transparent margin so the subject fills ~80–90% of the tile.
3. Area-average downsample to the pixel grid; remove remaining background cells
   connected to the border; map every remaining pixel to the nearest master palette
   swatch; make background pixels fully transparent.
4. Save RGBA PNG. Re-encode as true pixel art (never rely on a blurry resize or
   semi-transparent anti-aliased edges). Inspect at native size and enlarged
   nearest-neighbor; adjust prompt/crop/tolerance and regenerate if the subject is
   unclear, text appears, or stray pixels remain.

Use `scripts/build_preview_sheet.py` to produce labeled review sheets with enlarged
nearest-neighbor tiles and native-size previews on dark and light backgrounds.

## 5. Animated Pixel Art (Selective)

- Use animation only when motion genuinely improves comprehension or charm
  (bubbles, snow/particles, gentle bob/sway, twinkle, reveal). Keep most icons static.
- Study the animated reference folder first (frame counts, delays, loop behavior).
- Build animations on the final 16x16 pixel grid: 6–8 frames (up to ~16 only for
  simple particle loops), 4–8 master-palette colors, transparent background,
  infinite loop (`loop=0`), ~1.4–2.4 s cycle, 160–300 ms frame delays; use a single
  deliberate longer hold only for an expressive beat. Make first/last frame
  transition seamless; keep one moving idea; avoid flashing/rapid motion/clutter.
- Assemble GIF frames from 16x16 RGBA masters with Pillow (save with
  `save_all=True, append_images=..., duration=..., loop=0, disposal=2,
  transparency=0` after palette building). Validate every frame decodes.

## 6. Validation

- Static: `python -m yoto_songbuilder artwork validate <file>` must report valid,
  with no errors and no unexpected warnings (dimensions, transparency, pure black,
  fully transparent). Confirm 16x16 RGBA PNG, palette subset of master palette, no
  text, and readability at native size on dark and light swatches.
- Animated: verify 16x16 GIF signature, loop=0, expected frame count, frame delays
  and total loop duration, transparent background, ≤8 colors, all frames decode,
  and loop seam continuity. Record frame/timing metrics in the artwork report.
- Re-run `pytest` after code changes. Keep generated images, contact sheets, and
  source art under ignored `output/`; never commit binaries.

## 7. Safe Output Organization and Association

- Workspace layout:
  - `output/artwork/reference_audit/` — catalog + contact sheets
  - `output/artwork/pilot/` — pilot source, 16x16 icons, preview sheet
  - `output/artwork/final/` — all track icons, playlist cover, optional animations
  - `output/prepared/artwork/` — associated final artwork and manifests
- Use the finalized playlist/preparation manifest as source of truth for track
  order, titles, and metadata.
- Associate files through the existing CLI (it copies, validates, and records):
  ```powershell
  python -m yoto_songbuilder artwork set --prepared-dir output\prepared --playlist --image output\artwork\final\icons\playlist_cover.png --source "AI-generated original artwork" --license "Personal family use"
  python -m yoto_songbuilder artwork set --prepared-dir output\prepared --track 1 --image output\artwork\final\icons\01_slug.png --source "AI-generated original artwork" --license "Personal family use"
  python -m yoto_songbuilder artwork status --prepared-dir output\prepared
  ```
- Never overwrite existing associations without explicit `--force`; never modify
  source audio or reference images; never commit audio/artwork binaries.

## Testing

- Pilot 3–5 tracks across themes first; never auto-approve uncertain or low-quality
  results. Validate final set coverage with `artwork status` (`complete=YES` only
  when playlist + every track is associated and valid).
