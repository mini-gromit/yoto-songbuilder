# Yoto Music Toolkit

## Purpose
Prepare high-quality music collections for Yoto Make Your Own cards.

## Ecosystem Role
This repository is the independent **audio engine** behind Yoto Studio. It owns
recursive music discovery, multiple source roots, metadata extraction and
normalization, duplicate detection, FFmpeg conversion, output organization,
playlist audio preparation, validation manifests, and resumable processing.
- Keep it independently usable through a stable Python interface and CLI.
- It must not depend on `yoto-studio` or `song-sprite-gif`, and must not import
  from them.
- Track identity, projects, playlists, background jobs, AI configuration, and
  export orchestration belong to `yoto-studio`; do not add them here.
- Central architecture and contracts (sibling repository):
  - `../yoto-studio/AGENTS.md` - primary development instructions.
  - `../yoto-studio/docs/contracts/AUDIO_CONTRACT.md` - audio engine interface,
    profile, manifests, layouts, and status/error mapping.
  - `../yoto-studio/docs/contracts/TRACK_CONTRACT.md` - how audio assets map to
    studio track identity.
  - `../yoto-studio/docs/architecture/REPOSITORY_BOUNDARIES.md` - ownership and
    cross-repository change protocol.
- Relevant central skills:
  - `../yoto-studio/skills/python-engine-development/SKILL.md`
  - `../yoto-studio/skills/audio-library-processing/SKILL.md`
  - `../yoto-studio/skills/integration-testing/SKILL.md`
  - `../yoto-studio/skills/release-engineering/SKILL.md` (releases only)
- Changing manifests, public interfaces, or shared behavior starts with the
  contract, not the code.

## Project Configuration
- Repository: `C:\yoto-songbuilder`
- Read-only source: `C:\Users\Noah\Documents\Soulseek Downloads\complete`
- Working output: `C:\yoto-songbuilder\output\`
  - Inventory manifests: `output\manifests\`
  - Pilot output: `output\pilot\`
  - Playlist output: `output\prepared\` (upload-ready audio + manifests)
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
Re-verify before final packaging.

## Audio Policy
- Original downloads are read-only; never access sibling `downloading`.
- Only lossless sources are encoded (to MP3 224 kbps CBR, 44.1 kHz stereo).
- Existing lossy sources are never re-encoded: matching tracks pass through;
  non-matching lossy tracks are flagged for review and copied byte-for-byte
  only when `--include-flagged` is given explicitly.
- Preserve/normalize title, artist, and album metadata; fall back to filename
  for missing titles.

## Architecture
- Python package `yoto_songbuilder` with CLI (`python -m yoto_songbuilder`).
- `discovery.py`/`probe.py`/`inventory.py`: read-only inventory and manifests.
- `projection.py`/`playlist.py`: Yoto limit checks and playlist parsing.
- `converter.py`: single-track FFmpeg conversion/copy + FFprobe validation.
- `preparation.py`: playlist selection, preflight, safe retries, manifests.
- `cli.py`: `inventory`, `project`, `prepare` commands.
- `api.py`: stable public Python surface for embedding (Yoto Studio uses this);
  keep existing names and return shapes backward compatible.
- FFmpeg/FFprobe external tools; Python standard library and Pytest only for core.

## Mandatory Safety
- Original downloads are read-only.
- Never delete, move, rename, or modify source files.
- Never overwrite existing output without approval (`--force` is explicit).
- Never process incomplete downloads.
- Conversion and copy write to temporary files, validate, then promote atomically.
- Default to dry-run for processing operations (`prepare` requires `--execute`).
- Do not arbitrarily choose songs; the user supplies the playlist/order.
- Do not run real conversions/pilot without approval of the specific track.

## Security
- Never commit audio, credentials, output files, logs, or local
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
Local engine skills live in `.opencode/skills/<skill-id>/SKILL.md`, which is
OpenCode's native project discovery path. Cross-repository skills (engine
development, audio library processing, integration testing, release
engineering) live in `../yoto-studio/skills/`; read the relevant ones for work
that affects the studio contract or integration. Each skill's ID is its
directory name:
- `audio-preparation` - audio conversion and validation.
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
- Remaining acquisition: keep `playlists\additional_21_checklist.md` separate;
  do not download unauthorized content or invent files.
