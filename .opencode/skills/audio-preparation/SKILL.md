
---
name: audio-preparation
description: Prepare, convert, validate, and organize music files for Yoto MYO cards using FFmpeg and FFprobe.
---

# Audio Preparation Skill

## Before starting
- Read project AGENTS.md.
- Inspect configuration.
- Verify FFmpeg and FFprobe availability.
- Never modify original downloads.

## Discovery
- Recursively scan the configured complete directory.
- Support common FFmpeg audio formats.
- Ignore incomplete downloads.
- Extract metadata, duration, and file size.
- Detect duplicates and naming collisions.

## Conversion
Target:
- MP3
- 224 kbps CBR
- 44.1 kHz
- Stereo
- libmp3lame

Avoid unnecessary re-encoding.
Never upscale lossy sources.
Preserve useful metadata.

## Validation
Use FFprobe to verify:
- Codec.
- Bitrate.
- Sample rate.
- Channels.
- Duration.
- File readability.
- Metadata.

Only promote validated temporary files.

## Reporting
Generate:
- JSON manifest.
- CSV manifest.
- Processing logs.
- Failure report.
- Total duration.
- Total output size.
- Estimated Yoto capacity.

## Safety
- Dry-run by default.
- Preserve source files.
- Never silently overwrite.
- Support safe resume.
- Report errors rather than silently skipping them.
