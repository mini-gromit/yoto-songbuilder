# Yoto Music Toolkit

## Purpose
Prepare high-quality music collections for Yoto Make Your Own cards.

## Project Configuration
- Repository: `C:\yoto-songbuilder`
- Read-only source: `C:\Users\Noah\Documents\Soulseek Downloads\complete`
- Working output: `C:\yoto-songbuilder\output\` (manifests in `output\manifests\`)
- Final manual upload destination: `C:\Users\Noah\Documents\Yoto-Music`
- Target: Approximately 70 songs.
- Audio target: MP3, 224 kbps CBR, 44.1 kHz stereo.
- Soft storage ceiling: 475 MB (decimal MB).
- Yoto planning limits: 100 tracks, 100 MB per track, 60 minutes per track,
  500 MB total, 5 hours total. Re-verify official Yoto limits before final
  packaging.

## Audio Policy
- Original downloads are read-only and are never processed from `downloading`.
- Future conversion encodes lossless sources only.
- Lossy sources that match the target may pass through unchanged.
- Lossy sources that do not match the target are preserved without re-encoding
  and flagged in manifests for compatibility review. Never silently transcode
  lossy sources.

## Architecture
- Python package `yoto_songbuilder` with CLI (`python -m yoto_songbuilder`).
- FFmpeg and FFprobe.
- Pytest.
- Modular audio, artwork, and packaging components.
- JSON and CSV manifests.

## Mandatory Safety
- Original downloads are read-only.
- Never delete, move, rename, or modify source files.
- Never overwrite existing output without approval (`--force` is explicit).
- Never process incomplete downloads.
- Use temporary outputs and validate before promotion.
- Default to dry-run for new processing operations.

## Security
- Never commit audio, artwork, credentials, output files, logs, or local
  configuration. `.gitignore` is the backstop; keep secrets out of the repo.

## Engineering Standards
- Test substantial changes.
- Use fixtures for automated tests (synthetic media in temporary directories).
- Handle failures explicitly.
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

## Current Priority
1. ~~Foundation and read-only inventory (Phase 1)~~ Complete.
2. Audio conversion pipeline (Phase 2) - requires explicit approval.
3. Single-track pilot - requires explicit approval.
4. Full collection selection and preparation.
5. Existing artwork discovery.
6. Custom artwork automation.
7. Playlist packaging.
