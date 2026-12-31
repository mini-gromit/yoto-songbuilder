# Yoto Music

A personal music preparation toolkit for creating a high-quality **Yoto Make Your Own (MYO) music card**.

The goal is to build a curated music collection for offline listening on the Yoto Mini, with consistent audio quality and custom 16x16 pixel artwork for each track.

## Project Goals

- **Music collection:** Prepare approximately 70 songs for a personalized playlist.
- **Audio quality:** Standardize lossless sources to MP3 224 kbps CBR / 44.1 kHz / stereo while preserving source files and existing lossy files.
- **Artwork:** Use legitimate existing/user-provided artwork where suitable, with validated 16x16 Yoto icons.
- **Organization:** Keep audio, artwork, metadata, and playlist files organized.
- **Reliability:** Validate prepared files and ensure the finished collection meets Yoto MYO requirements.

## Configuration

| Setting | Path / Value |
| --- | --- |
| Repository | `C:\yoto-songbuilder` |
| Read-only source | `C:\Users\Noah\Documents\Soulseek Downloads\complete` |
| Read-only icon reference | `C:\Users\Noah\Documents\Soulseek Downloads\icons` |
| Working output | `C:\yoto-songbuilder\output\` |
| Pilot output | `C:\yoto-songbuilder\output\pilot\` |
| Prepared playlist output | `C:\yoto-songbuilder\output\prepared\` |
| Final manual upload destination | `C:\Users\Noah\Documents\Yoto-Music` |
| Audio target | MP3, 224 kbps CBR, 44.1 kHz, stereo (`libmp3lame`) |
| Soft storage ceiling | 475 MB |

### Verified Yoto specifications (2026-12-31)

From official Yoto support pages (article content last updated 2026-07-20):
- **MYO limits:** 100 tracks per card; 100 MB / 60 minutes maximum per track; 500 MB / 5 hours maximum total audio per card. ([source](https://support.yotoplay.com/en_gb/how-much-audio-fits-on-a-make-your-own-card-r1ssdFimfl))
- **Audio formats:** Yoto accepts MP3 or AAC/M4A uploads; this project still targets MP3 for converted lossless sources. ([source](https://support.yotoplay.com/en-US/make-your-own-cards-overview-11556))
- **Custom icons:** PNG, GIF, JPG, TIF or SVG accepted; best results with a 16x16 PNG with transparent background; avoid pure black (it does not show on the display). ([source](https://support.yotoplay.com/en_gb/how-to-add-custom-icons-to-your-yoto-cards-B1MhdKjQGg))

Re-verify official Yoto limits before final packaging.

## Workflow Overview

### 1. Read-only inventory

```powershell
# Default dry-run: report only, no files written
python -m yoto_songbuilder inventory --dry-run

# Write output\manifests\inventory.json and inventory.csv
python -m yoto_songbuilder inventory --write-manifests
```

The inventory scans the source recursively, skips `downloading`, symlinks, and incomplete suffixes, captures FFprobe metadata, SHA-256 hashes for exact duplicates, filename collisions, and lossless/lossy classification:
- `convert_lossless`: lossless source, future conversion candidate.
- `passthrough`: lossy source matching MP3 224 kbps / 44.1 kHz / stereo.
- `review_lossy_mismatch`: lossy source that differs from the target; never re-encoded, flagged for review.
- `probe_failed`: corrupt/empty/unreadable candidate, reported explicitly.

Current real inventory: 49 audio files (35 FLAC, 13 MP3, 1 AAC/M4A), no duplicates or collisions. All 49 project to 303.84 MB / 2.794 h, within limits.

### 2. Playlist selection and projection

A playlist is a plain text file of source-relative paths in playback order (one per line, blank lines and `#` comments ignored). Create it explicitly — the tool does not choose songs:

```text
artist/album/song.flac
artist/album/another.mp3
```

```powershell
python -m yoto_songbuilder project --playlist selected.txt
python -m yoto_songbuilder project --playlist selected.txt --exclude "artist/album/another.mp3" --json
```

Missing paths are reported as errors (a missing-track report) and nothing is converted until the playlist resolves cleanly. Duplicate paths and duplicate content (same SHA-256) are rejected.

### 3. Pilot (single track)

```powershell
python -m yoto_songbuilder prepare --track "andreas/Cruel Sun (1992)/Rusted Root - Cruel Sun - 02 - Send Me On My Way.flac" --dry-run
python -m yoto_songbuilder prepare --track "<approved-relative-path>" --execute
```

Default `prepare` mode is dry-run; `--execute` performs the conversion/copy into `output\pilot\`. Real pilot execution requires explicit approval of the specific track.

### 4. Playlist preparation

```powershell
python -m yoto_songbuilder prepare --playlist selected.txt --dry-run
python -m yoto_songbuilder prepare --playlist selected.txt --execute
```

Options:
- `--output-dir PATH`: defaults to `output\prepared` for playlists and `output\pilot` for `--track`.
- `--exclude RELPATH` (repeatable): remove selected tracks from the playlist.
- `--include-flagged`: allow flagged lossy tracks to be copied unchanged (byte-for-byte passthrough; never transcoded).
- `--force`: explicitly allow replacing existing generated outputs in that output directory (same selection only; different selections require a fresh output directory).
- `--missing-report PATH`: write a JSON selection/missing-track/duplicate report (including during dry-run); refuses overwrite without `--force`.
- `--metadata-overrides PATH`: JSON file applying output-only metadata overrides for selected tracks. Format: a JSON object keyed by source-relative path, with any of `title`, `artist`, `album`, `track`. Original source files are never modified. Example:

```json
{
  "Surname2948/Thrill of the Arts/02 Back Pocket.flac": {
    "title": "Back Pocket",
    "artist": "Vulfpeck",
    "album": "Thrill of the Arts",
    "track": 2
  }
}
```

- `--ffmpeg PATH`, `--ffprobe PATH`, `--conversion-timeout SECONDS`, `--probe-timeout SECONDS`.

Preparation behavior:
- Lossless sources are encoded with FFmpeg/libmp3lame to MP3 224 kbps CBR, 44.1 kHz stereo. FFmpeg runs with `-xerror`, so corrupt/truncated sources fail instead of promoting partial audio.
- Existing lossy sources are copied byte-for-byte without re-encoding; flagged lossy tracks block preparation unless `--include-flagged` is passed.
- Metadata title/artist/album/track is cleaned and preserved; missing title falls back to the filename stem; `--metadata-overrides` corrections apply to prepared output only.
- Outputs receive deterministic numbered filenames: `audio\01 - Title - Artist.mp3`.
- Each output is written to a temporary file, validated with FFprobe (codec, bitrate, sample rate, channels, duration, metadata; copied files also checked by SHA-256), then atomically promoted.
- Reruns validate and skip already-prepared outputs recorded in `preparation.json`; conflicting user files are never overwritten.
- Yoto limits (100 tracks, 100 MB and 60 min per track, 500 MB and 5 h total) are enforced before execution and reported after execution.
- Missing tracks, duplicate paths/content, flagged tracks, limit violations, and output conflicts abort preflight before any file is written.

Output layout:

```text
output\prepared\
  audio\
    01 - Title - Artist.mp3
    02 - ...
  preparation.json    # full plan/results, sources, formats, validation, limits
  preparation.csv     # flat human-readable spreadsheet
  artwork\
    artwork.json
    artwork.csv
    playlist.png      # if associated
    icons\
      01.png
      02.png
```

### 5. Artwork and finishing

Artwork must be chosen/associated explicitly; the tool does not automatically assign uncertain matches. The reference directory `C:\Users\Noah\Documents\Soulseek Downloads\icons` is read-only; a bare filename such as `001.png` given to `artwork set --image` resolves against that reference directory.

```powershell
# Validate one image
python -m yoto_songbuilder artwork validate "C:\Users\Noah\Documents\Soulseek Downloads\icons\001.png"

# Inspect the read-only reference folder
python -m yoto_songbuilder artwork reference

# Associate playlist artwork and per-track icons (order number or source path)
python -m yoto_songbuilder artwork set --playlist --image 001.png --source "Soulseek icons reference" --license "unspecified"
python -m yoto_songbuilder artwork set --track 1 --image 001.png --source "Soulseek icons reference" --license "unspecified"
python -m yoto_songbuilder artwork set --track "artist/album/song.flac" --image "C:\path\to\icon.png"

# Check coverage/validity (exit code 0 only when playlist + all tracks are associated)
python -m yoto_songbuilder artwork status
```

`artwork set` validates the file, copies it into `output\prepared\artwork\`, and records source/license/validation in `artwork.json` and `artwork.csv`. Existing associations are not overwritten without `--force`. Artwork binaries and all outputs are gitignored.

### Custom artwork direction (in progress)

- Reference audit: 10 static PNGs (8 native 16x16; 128/288 px exceptions) and 6 animated 16x16 GIFs (3–9 colors, 6–16 frames, 1.44–2.88 s infinite loops). Catalog and contact sheets: `output\artwork\reference_audit\`.
- Style guide: `docs\artwork_style_guide.md` — "Hearthlight Storybook Pixels"; shared 16-color palette in `docs\artwork_palette.json`.
- Reusable skill (OpenCode native discovery path): `.opencode\skills\yoto-artwork\SKILL.md` with optional Pillow helper scripts `pixelize_icon.py` and `build_preview_sheet.py`; prompt pack in `docs\artwork_prompts.md`.
- Pilot status: built-in image generation failed with `Invalid credential` for model `opencode/muse-image-2.0`; no external paid service was used. Five provisional hand-authored (non-AI) 16x16 mockups and preview sheet remain in `output\artwork\pilot\` for reference only.
- **User-provided 49-icon sheet (current initial-playlist artwork):** `icons\yoto_49_sprite_sheet_112x112.png` split 7x7 into 49 individual 16x16 PNGs in `output\artwork\provided_split\icons\` (pixel-identical to `icons\yoto_49_icons_16px.zip`). All 49 validate: opaque full-bleed RGB PNGs, 22–24 colors, zero pure-black pixels; only warning is no transparency (full colored backgrounds are intentional). Icons `01`–`48` are associated with prepared tracks `01`–`48` in `output\prepared\artwork\`; icon `49` is reserved for the seasonal `Spooky Scary Skeletons` card and not associated. Playlist cover artwork was not supplied, so `artwork status` reports 48 associated, `missing: ['playlist']`.

## Uploading the Finished Card

1. Run `artwork status` until it reports `complete=YES`.
2. Review `output\prepared\preparation.json` (formats, limits, warnings) and `artwork\artwork.json`.
3. Optionally copy `output\prepared\` to `C:\Users\Noah\Documents\Yoto-Music` as your final archive/upload staging folder.
4. On a computer, sign in at <https://my.yotoplay.com/my-cards> with the same email as the Yoto app.
5. Select **New Playlist → Make New**, and upload the numbered files from `output\prepared\audio\` **in order** (01, 02, ...). Give the playlist a name.
6. Use the artist-palette icon next to each track to upload/select the matching icon from `output\prepared\artwork\icons\01.png` etc. (and the playlist artwork if desired). Tap **Save**.
7. In the Yoto app, open the new playlist → three-dot menu → **Link to a Card**, insert the blank Make Your Own card into the player, and confirm **Link**. Reinsert the card to play.

Source: [How to add your own MP3 files to a Yoto card](https://support.yotoplay.com/en_gb/how-to-add-your-own-mp3-files-to-a-yoto-card-rJl2utiQfe) and [How to add custom icons](https://support.yotoplay.com/en_gb/how-to-add-custom-icons-to-your-yoto-cards-B1MhdKjQGg).

## Project Playlist Files

- `playlists\initial_playlist.txt` — finalized ordered initial playlist: **48 tracks** (the 49-track draft minus `Spooky Scary Skeletons`, reserved for a future seasonal card in `playlists\seasonal_future.txt`). Four sections retained; Andrew Peterson tracks remain together in wind-down.
- `playlists\metadata_overrides.json` — output-only correction for `Back Pocket` (Vulfpeck / Thrill of the Arts / track 2).
- `playlists\additional_21_checklist.md` — acquisition checklist of 21 proposed additions to reach ~69–70 tracks. No files were downloaded or invented.

## Status and Remaining Blockers

- **Phase 1 inventory:** complete; manifests generated in `output\manifests\` (49 available source files).
- **Phase 2 conversion engine:** complete and tested; FFmpeg now uses `-xerror` so source decode errors abort safely.
- **Phase 3 pilot:** real pilot succeeded for `Rusted Root - Send Me On My Way` in `output\pilot\` (224 kbps CBR, 44.1 kHz stereo, 8,304,173 bytes, metadata preserved, source unchanged).
- **Phase 4 playlist preparation:** initial **48-track** playlist prepared and validated in `output\prepared\` using `--include-flagged` and `playlists\metadata_overrides.json`. Actual output: **298.875 MB, 2.759 h, 47 MP3 (35 converted lossless + 12 passthrough) + 1 AAC/M4A passthrough**; all 13 lossy outputs byte-identical to sources; all 48 output files decode cleanly and match manifest hashes. Within 475 MB soft ceiling and official Yoto limits. Known source issue: `Chattermax` FLAC has a decode error near the end, so its valid output is 80.712 s vs the 81.36 s FLAC header (0.647 s shorter); replace source if a full-length version is available.
- **Phase 5 artwork:** validation/association implemented and tested; reference directory has 10 PNGs (read-only). Individual artwork associations intentionally not assigned yet; `artwork set`/`artwork status` are ready for the prepared playlist.
- **Remaining to ~70:** source currently has 49 files and initial playlist has 48; the separate 21-song acquisition checklist brings the planned total to 69 tracks (~70) once obtained legitimately and re-inventoried.

## Technology

- Python 3.11+ (standard library only; FFmpeg/FFprobe external tools)
- FFmpeg / FFprobe
- Pytest
- JSON and CSV manifests
