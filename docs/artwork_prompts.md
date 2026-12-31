# Artwork Prompt Pack — Hearthlight Storybook Pixels

Reusable prompt patterns and the five pilot concepts. Generation uses the built-in
image tool (`tools.generate_image`, provider model `opencode/muse-image-2.0` when
available). Do not use external paid services without approval.

## Common Style Prompt (prefix)

> Original family-friendly pixel-art icon concept for a Yoto audio track icon.
> Single centered emblem filling the square, bold chunky silhouette, flat clean
> color blocks, 2 to 3 tone shading, crisp pixel-art edges, no gradients, no texture
> noise, no tiny details, no text, no letters, no logo, no watermark, no copyrighted
> characters, no artist likeness, no album cover, no pure black. Cohesive warm
> storybook palette: sunny yellow, amber orange, coral pink, berry red, leaf green,
> forest green, sky blue, ocean blue, deep teal, warm cream, deep indigo-plum.
> Isolated on a completely flat solid magenta #ff00ff background with no shadow and
> no border. Designed to remain readable when reduced to a 16x16 pixel icon.

## Negative/Constraint Checklist

- No text, letters, numbers, UI, frames, borders, watermark, logo, signature.
- No existing cartoon/character IP, album art, artist likeness, brand mascot.
- No gradients, painterly texture, photorealism, 3D render, drop shadow, glow.
- No thin lines (<2 px at final size), repeated tiny patterns, dithering noise.
- Avoid pure black subject fills; use deep indigo-plum ink for outlines/shadows.
- Keep one clear focal subject plus at most one small supporting accent.

## Pilot Subjects

1. **Send Me On My Way** — a cheerful winding golden path curling over two rounded
   green hills toward a big warm rising sun with simple short rays; one tiny cream
   cloud. Hopeful, upbeat journey feeling.
2. **Walking on Sunshine** — a beaming golden sun with thick rounded rays and a
   simple happy closed-eye smile, warm yellow and amber face, a small aqua cloud
   puff in one lower corner. Bright, classic, sunny joy.
3. **Chattermax** — an original playful wind-up toy robot face with a little antenna,
   big cheerful round eyes, a wide happy smile, rounded coral-orange head, small teal
   ear bolts, and one tiny floating yellow music note. Quirky, energetic, music-box
   fun. Completely original generic toy robot, not resembling any existing cartoon
   character.
4. **Baby Beluga** — a chubby baby beluga whale calf with a soft sky-blue back, warm
   cream-white belly, small rounded flipper, friendly closed-eye smile, and a tiny
   heart-shaped water spout above its head, with one small curved blue wave
   underneath. Gentle, cozy, bedtime lullaby feeling.
5. **Electric Love** — a bold chunky coral-pink heart with a bright cyan lightning
   bolt zig-zagging across the center, two tiny sunny-yellow spark stars beside it.
   Playful electric pop energy, simple strong heart silhouette.

## Post-Processing Command

```powershell
python .opencode\skills\yoto-artwork\scripts\pixelize_icon.py `
  --input output\artwork\pilot\source\<generated>.png `
  --output output\artwork\pilot\icons\<nn_slug>.png `
  --palette docs\artwork_palette.json --background auto --tolerance 70 --inner-size 14

python .opencode\skills\yoto-artwork\scripts\build_preview_sheet.py `
  --input-dir output\artwork\pilot\icons `
  --output output\artwork\pilot\pilot_preview_sheet.png --scale 8 --cols 5
```
