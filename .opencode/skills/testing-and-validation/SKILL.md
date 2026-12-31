
---
name: testing-and-validation
description: Create and execute unit, integration, and regression tests for the Yoto Music Toolkit.
---

# Testing and Validation Skill

## Principles
- Test components independently.
- Use small synthetic fixtures.
- Never use the entire music collection as a test fixture.
- Never modify original downloads during testing.
- Never fabricate test results.

## Audio tests
- FLAC conversion.
- WAV conversion.
- MP3 passthrough.
- MP3 re-encoding.
- AAC conversion.
- Metadata preservation.
- Corrupt input handling.
- Duplicate detection.
- Filename collisions.

## Filesystem tests
- Recursive discovery.
- Incomplete directory exclusion.
- Source preservation.
- Existing output handling.
- Interrupted jobs.
- Safe reruns.

## Artwork tests
- Image dimensions.
- Transparency.
- Invalid image rejection.
- Missing artwork handling.
- Manifest correctness.

## Completion criteria
- Relevant tests pass.
- Failures are explained.
- No destructive side effects.
- Output validation succeeds.
- Actual results are documented.

## Regression
Run relevant existing tests after meaningful changes.
Run the complete suite before declaring a milestone complete.
