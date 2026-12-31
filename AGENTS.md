# Yoto Music Toolkit

## Purpose
Prepare high-quality music collections for Yoto Make Your Own cards.

## Project Configuration
- Repository: `C:\yoto-songbuilder`
- Read-only source: `C:\Users\Noah\Documents\Soulseek Downloads\complete`
- Read-only icon reference: `C:\Users\Noah\Documents\Soulseek Downloads\icons`
- Read-only animated reference: `C:\Users\Noah\Documents\Soulseek Downloads\icons\animated`
- Working output: `C:\yoto-songbuilder\output\`
  - Inventory manifests: `output\manifests\`
  - Artwork workspace: `output\artwork\` (reference_audit, pilot, final, reports)
  - Pilot output: `output\pilot\`
  - Playlist output: `output\prepared\` (upload-ready audio + manifests + artwork)
- Final manual upload destination: `C:\Users\Noah\Documents\Yoto-Music`
- Target: Approximately 70 songs.
- Audio target: MP3, 224 kbps CBR, 44.1 kHz stereo (`libmp3lame`).
- Soft storage ceiling: 475 MB (decimal MB).

## Verified Yoto Specifications (2026-12-31)
Official Yoto support pages (content last updated 2026-07-20):
- MYO limits: 100 tracks per card; 100 MB / 60 minutes maximum per track;
  500 MB / 5 hours maximum total audio per card.
  Source: https://support.yotoplay.com/en_gb/how-much-audio-fits-on-a-make-your-own-card-r1ssdFimfl
- Supported audio upload formats: MP3 or AAC/M4A. Our target remains MP3.
  Source: https://support.yotoplay.com/en-US/make-your-own-cards-overview-11556
- Custom icons: PNG, GIF, JPG, TIF or SVG accepted; best results with a 16x16
  PNG with transparent background; avoid pure black (not shown on display).
  Source: https://support.yotoplay.com/en_gb/how-to-add-custom-icons-to-your-yoto-cards-B1MhdKjQGg
Re-verify before final packaging.

## Audio Policy
- Original downloads are read-only; never access sibling `downloading`.
- Icon reference directory is read-only; use only for artwork reference/copying.
- Only lossless sources are encoded (to MP3 224 kbps CBR, 44.1 kHz stereo).
- Existing lossy sources are never re-encoded: matching tracks pass through;
  non-matching lossy tracks are flagged for review and copied byte-for-byte
  only when `--include-flagged` is given explicitly.
- Preserve/normalize title, artist, and album metadata; fall back to filename
  for missing titles.

## Artwork Policy
- Reference folders (static and `animated`) are strictly read-only; never modify,
  move, or copy references as final art. Create original interpretations inspired
  by their craft; no copyrighted characters, album covers, artist likenesses, or
  logos.
- User-provided artwork in `C:\yoto-songbuilder\icons\` is read-only input too
  (ignored by Git): the 49-icon sprite sheet is the current source of truth for the
  initial playlist. Separate it with `split_sprite_sheet.py` into
  `output\artwork\provided_split\`, validate, and associate through `artwork set`.
- Style direction and palette for future/custom artwork:
  `docs/artwork_style_guide.md` and `docs/artwork_palette.json` (Hearthlight 16; no
  pure black).
- Reusable procedures: `.opencode/skills/yoto-artwork/SKILL.md` plus helper scripts
  under `.opencode/skills/yoto-artwork/scripts/` (Pillow optional for these scripts;
  core CLI remains standard-library only).
- Pilot art direction must be approved before bulk generation; keep generated assets
  in ignored `output/artwork/` and associate through `artwork set`.
- Never claim an image was AI-generated if generation failed or was hand-authored;
  never use external paid services without approval.

## Architecture
- Python package `yoto_songbuilder` with CLI (`python -m yoto_songbuilder`).
- `discovery.py`/`probe.py`/`inventory.py`: read-only inventory and manifests.
- `projection.py`/`playlist.py`: Yoto limit checks and playlist parsing.
- `converter.py`: single-track FFmpeg conversion/copy + FFprobe validation.
- `preparation.py`: playlist selection, preflight, safe retries, manifests.
- `artwork.py`: artwork validation and association manifests.
- `cli.py`: `inventory`, `project`, `prepare`, `artwork` commands.
- FFmpeg/FFprobe external tools; Python standard library and Pytest only for core.

## Mandatory Safety
- Original downloads and icon reference files are read-only.
- Never delete, move, rename, or modify source or reference files.
- Never overwrite existing output without approval (`--force` is explicit).
- Never process incomplete downloads.
- Conversion and copy write to temporary files, validate, then promote atomically.
- Default to dry-run for processing operations (`prepare` requires `--execute`).
- Do not arbitrarily choose songs; the user supplies the playlist/order.
- Do not run real conversions/pilot without approval of the specific track.

## Security
- Never commit audio, artwork, credentials, output files, logs, or local
  configuration. `.gitignore` is the backstop; keep secrets out of the repo.

## Engineering Standards
- Test substantial changes with synthetic fixtures in temporary directories.
- Handle failures explicitly; never silently transcode or skip errors.
- Avoid unnecessary dependencies and abstractions.
- Keep documentation current.
- Never claim tests passed without executing them.

## Workflow
1. Inspect before modifying.
2. Plan substantial changes.
3. Implement complete, coherent components.
4. Run relevant tests.
5. Review results.
6. Commit meaningful completed milestones.
7. Request approval before real collection processing.

## Skills
Project skills live in `.opencode/skills/<skill-id>/SKILL.md`, which is OpenCode's
native project discovery path. Each skill's ID is its directory name:
- `audio-preparation` - audio conversion and validation.
- `yoto-artwork` - artwork discovery and custom 16x16 generation.
- `testing-and-validation` - tests and regression checks.

Read the relevant skill instructions before performing the matching work.
Do not load unrelated skills unnecessarily.

Other agents (e.g. Kimi Code, Claude Code) may not discover `.opencode/skills`
automatically. If you switch agents, verify its skill convention and add a
compatibility path/config pointing at this folder rather than duplicating skills.

## Current Status
- Phase 1 inventory: complete (real source: 49 audio files, 35 lossless FLAC,
  13 MP3, 1 AAC/M4A; 0 duplicates/collisions).
- Phase 2 conversion engine: complete and tested; FFmpeg uses `-xerror` so
  corrupt/truncated sources fail instead of promoting partial audio.
- Phase 3 pilot: real conversion succeeded for Rusted Root - Send Me On My Way
  in `output\pilot\`; source verified unchanged.
- Phase 4 playlist preparation: initial 48-track playlist prepared and validated
  in `output\prepared\` from `playlists\initial_playlist.txt` with
  `--include-flagged` and output-only `playlists\metadata_overrides.json`
  (Back Pocket -> Vulfpeck / Thrill of the Arts / track 2). Spooky Scary
  Skeletons is excluded and reserved in `playlists\seasonal_future.txt`.
  Actual output: 298.875 MB, 2.759 h, 47 MP3 + 1 AAC/M4A; 35 lossless
  converted, 13 flagged lossy copied byte-for-byte; within 475 MB soft ceiling
  and official limits. Known source issue: Chattermax FLAC has a decode error
  near the end; output is valid but 0.647 s shorter than the FLAC header.
- Phase 5 artwork: validation/association implemented and tested; reference audit
  complete (10 static PNGs + 6 animated GIFs; catalog/contact sheets in
  `output\artwork\reference_audit\`); style guide/palette/skill created.
  Built-in image generation (`tools.generate_image`, model
  `opencode/muse-image-2.0`) failed with `Invalid credential`, so AI generation is
  blocked. User then supplied `C:\yoto-songbuilder\icons\` with
  `yoto_49_sprite_sheet_112x112.png`, `yoto_49_icons_16px.zip`, and a review sheet;
  the sprite sheet was split 7x7 into 49 verified 16x16 PNGs in
  `output\artwork\provided_split\icons\`. All 49 pass validation (opaque full-bleed
  PNGs, 22-24 colors, zero pure-black pixels; warning only: no transparent pixels).
  Icons 01-48 are associated with prepared tracks 01-48 in
  `output\prepared\artwork\`; icon 49 is reserved for Spooky Scary Skeletons and
  not associated. Playlist cover artwork was not supplied and is the only missing
  artwork target (`artwork status`: 48 associated, missing=['playlist']).
- Remaining acquisition: keep `playlists\additional_21_checklist.md` separate;
  do not download unauthorized content or invent files.
