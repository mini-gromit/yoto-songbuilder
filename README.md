# Yoto Music

A personal music preparation toolkit for creating a high-quality **Yoto Make Your Own (MYO) music card**.

The goal is to build a curated music collection for offline listening on the Yoto Mini, with consistent audio quality and custom 16x16 pixel artwork for each track.

## Project Goals

- **Music collection:** Prepare approximately 70 songs for a personalized playlist.
- **Audio quality:** Standardize compatible tracks to high-quality MP3 audio while preserving source files.
- **Artwork:** Find existing suitable artwork where possible and create custom 16x16 pixel art when needed.
- **Organization:** Keep audio, artwork, metadata, and playlist files organized.
- **Reliability:** Validate prepared files and ensure the finished collection meets Yoto MYO requirements.

## Planned Workflow

1. Discover and catalog the available music files. *(Phase 1 - implemented)*
2. Build and test the audio preparation pipeline. *(Phase 2 - pending approval)*
3. Prepare and validate a single-track audio pilot.
4. Process the selected music collection.
5. Discover or create artwork for each song.
6. Assemble and validate the final Yoto playlist.

## Configuration

| Setting | Path / Value |
| --- | --- |
| Repository | `C:\yoto-songbuilder` |
| Read-only source | `C:\Users\Noah\Documents\Soulseek Downloads\complete` |
| Working output | `C:\yoto-songbuilder\output\` |
| Final manual upload destination | `C:\Users\Noah\Documents\Yoto-Music` |
| Audio target | MP3, 224 kbps CBR, 44.1 kHz, stereo |
| Soft storage ceiling | 475 MB |

Yoto planning limits (re-verify before final packaging): 100 tracks, 100 MB per track, 60 minutes per track, 500 MB total, 5 hours total.

## Phase 1: Read-Only Inventory

The inventory command recursively scans the source directory without modifying it. It skips `downloading` directories, symlinks, and incomplete download suffixes, reads metadata with FFprobe, hashes files with SHA-256 to find exact duplicates and filename collisions, and projects size/duration against Yoto limits.

Classification:
- **Lossless** (`convert_lossless`): future conversion candidate (encoded at 224 kbps CBR in a later phase).
- **Lossy matching target** (`passthrough`): preserved unchanged.
- **Lossy differing from target** (`review_lossy_mismatch`): preserved without re-encoding and flagged for compatibility review.
- **Probe failure** (`probe_failed`): corrupt, empty, or unreadable audio candidates are reported explicitly.

### Usage

Run from `C:\yoto-songbuilder`:

```powershell
# Default dry-run: report only, no files written
python -m yoto_songbuilder inventory --dry-run

# Write output\manifests\inventory.json and inventory.csv
python -m yoto_songbuilder inventory --write-manifests

# Re-run and explicitly replace existing manifests
python -m yoto_songbuilder inventory --write-manifests --force

# Project a selected playlist from a saved manifest
python -m yoto_songbuilder project --playlist selected.txt

# Run automated tests with synthetic fixtures
pytest
```

A playlist file is a plain text list of source-relative paths (one per line, `#` comments allowed), for example:

```text
artist/album/song.flac
artist/album/another.mp3
```

## Output Layout

```text
output/
  manifests/
    inventory.json    # full entries, duplicates, collisions, warnings, projections
    inventory.csv     # flat per-file spreadsheet
```

Source files are never written to. Audio conversion is not implemented yet; Phase 2 requires explicit approval.

## Technology

- Python 3.11+ (standard library only; FFmpeg/FFprobe external tools)
- FFmpeg / FFprobe
- Pytest
- JSON and CSV manifests

## Status

**Phase 1 complete** - read-only inventory, manifests, and Yoto limit projections implemented and tested. Phase 2 (audio conversion) not started.
