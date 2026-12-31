
---
name: yoto-artwork
description: Discover existing Yoto-compatible artwork and develop consistent custom 16x16 pixel art for music tracks.
---

# Yoto Artwork Skill

## Objective
Find suitable existing artwork before generating custom icons.

## Discovery priority
1. Official Yoto artwork resources.
2. Existing Yoto-compatible community icons.
3. Reusable public pixel art.
4. Custom-generated artwork.

## Matching
- Use track title and artist metadata.
- Verify artwork actually matches the song.
- Record original source and licensing.
- Flag uncertain matches for review.
- Avoid duplicate artwork when possible.

## Technical requirements
- Target Yoto's 16x16 display.
- Prefer transparent PNG.
- Use high-contrast, recognizable silhouettes.
- Account for Yoto-specific display limitations.
- Preview at actual display size.

## Custom generation
- Establish a consistent visual style.
- Avoid tiny details and text.
- Generate artwork specifically for the native pixel grid.
- Validate all images before approval.

## Output
Maintain an artwork manifest containing:
- Track ID.
- Song title.
- Artist.
- Artwork filename.
- Source.
- License.
- Match confidence.
- Approval status.
- Custom artwork requirement.

## Testing
Start with five songs.
Never automatically approve uncertain matches.
