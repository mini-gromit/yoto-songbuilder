# Yoto Artwork Style Guide — "Hearthlight Storybook Pixels"

Project-specific art direction for custom/future artwork. Reusable procedures
live in `.opencode/skills/yoto-artwork/SKILL.md`; permanent project rules live in
`AGENTS.md`.

> **Current status update:** the 48-track initial playlist uses the user-provided
> 49-icon sprite sheet in `icons/yoto_49_sprite_sheet_112x112.png` (split into
> `output/artwork/provided_split/icons/01.png..49.png`, icons 01–48 associated with
> tracks 01–48, icon 49 reserved for the seasonal Spooky card). The Hearthlight
> direction below remains the style guide for future additions, seasonal/custom
> icons, and any AI-generated replacement artwork once an image credential is
> available.

## Reference Audit Summary

Read-only references inspected: 10 static PNGs in `...\Soulseek Downloads\icons`
and 6 animated GIFs in `...\icons\animated`. Full catalog and contact sheets are in
`output\artwork\reference_audit\` (`reference_catalog.json/.csv`,
`contact_sheet_static.png`, `contact_sheet_animated.png`).

- **Static:** mostly native 16x16 transparent PNGs with one centered subject, chunky
  readable silhouettes, warm/cool saturated colors, no text. Two larger references
  (288x288 whale, 128x128 fox) use very small palettes (5–6 colors) and scale cleanly.
- **Strongest static references:** `18146.png` (yellow bear face on red — bold shape,
  instant read, strong warm contrast), `9401.png` (brown creature/squirrel — charming
  face and cohesive warm palette), `006.png` (white bird — crystal-clear silhouette
  and orange accent), `002.png` (green creature — vivid high-contrast read),
  `1044.png` (fox — limited warm palette, strong silhouette).
- **Use with caution:** `001.png`, `003.png`, `004.png` (gray/dark low-contrast
  subjects against dark display), `005.png` (olive/brown busy shading), and the
  larger `10066.png`/`1044.png` (not natively 16x16; `10066.png` has pure black pixels
  that disappear on Yoto). Learn from their palette/shape discipline, not their issues.
- **Animated:** all 16x16 GIF, transparent, loop forever (`loop=0`), 3–9 colors,
  6–16 frames, 1.44–2.88 s cycles. Best examples: `bathtub-bubbling.gif` (clear
  bubbles particle cycle), `ghost-floating.gif` (3-color, expressive minimal bob/blink),
  `jellyfish-floating.gif` (gentle sway with non-uniform 210/330 ms timing),
  `snowman-snowing.gif` (16-frame falling particles). `hearts-rainbow.gif` is a
  palette cycle only; `sunglasses-lifting.gif` demonstrates intentional long holds
  (1350 ms, 750 ms) mixed with quick beats.

## Visual Direction

**Hearthlight Storybook Pixels:** a set of warm, charming, enamel-pin-like pixel
emblems from one storybook toybox. Each track gets one original, meaningful motif
that reads instantly at actual 16x16 size on a dark Yoto display.

### Pillars

1. **One clear subject per icon.** A single emblem, face, creature, or object;
   optional small supporting accent (one note, spark, wave, cloud). No scenes, text,
   letters, logos, album covers, artist likenesses, or copyrighted characters.
2. **Chunky, readable silhouette.** Subject fills roughly 80–90% of the 16x16 canvas
   with at least a 1-pixel transparent outer margin. Thick rounded masses, limb/
   feature strokes at least 2 px at native size, strong negative-space separation.
3. **Shared palette, per-icon temperature.** Use only the Hearthlight 16 master
   palette (`docs/artwork_palette.json`). Each icon normally uses 5–10 swatches from
   it: a dominant warm or cool family, one contrasting accent, cream/white highlight,
   and ink `#1b1b2a` for outlines/deepest shadow. Never use pure black `#000000`.
4. **Expressive, family-friendly charm.** Big simple eyes or closed happy arcs, tiny
   smile, rounded shapes, friendly posture. Playful, warm, imaginative, never scary
   or cynical.
5. **Clean pixel edges and deliberate clusters.** Hard-edged pixels only, no blurry
   anti-aliasing, no dithering noise, no single-pixel confetti. 2–3 tone shading:
   highlight on upper-left, base midtone, shadow on lower-right; avoid pillow shading
   or excessive outline colors.
6. **High contrast on dark displays.** Avoid dark subjects with no bright accents;
   ensure the main silhouette separates from the dark Yoto background via cream,
   yellow, coral, sky, or leaf values. Verify on both dark and light backgrounds.
7. **Consistent composition.** Centered emblem, slight bottom grounding, facing
   forward or a lively 3/4 angle. Keep face/protagonist focal point around center.
8. **Original interpretations, not copies.** Translate the song's mood/theme into a
   new symbol. Do not reproduce references, characters, covers, logos, or artist
   likenesses. AI-generated source art is original high-res concept art; final icons
   are rebuilt on the 16x16 grid with the master palette.

### Master Palette (Hearthlight 16)

| Name | Hex | Use |
| --- | --- | --- |
| ink | `#1b1b2a` | outlines, deepest shadow (never pure black) |
| deep_teal | `#16425b` | night/water shadow |
| ocean | `#2f7fb8` | water, blue midtone |
| sky | `#7fd1e8` | water highlight, cool accent |
| cream | `#fff4d6` | warm highlight, belly, paper, path |
| warm_white | `#f7f7f2` | clouds, snow, eye whites |
| sunshine | `#ffd45a` | sun, joy, stars, party accent |
| amber | `#ffb02e` | golden midtone/shadow |
| warm_orange | `#f08a3c` | wood, warm skin/fur, autumn |
| coral | `#ff6b5e` | playful red-orange, hearts, toys |
| berry | `#d6456b` | pink/red midtone |
| deep_red | `#9c2f3f` | red shadow, berry shade |
| leaf | `#63bf4a` | plants, bright green |
| forest | `#2f6f3b` | foliage shadow |
| warm_brown | `#6b4423` | wood, earth, warm dark |
| lavender | `#9b7bd4` | dreamy/magical accent, night sky |

## Static Icon Rules

- Native deliverable: 16x16 PNG, RGBA, transparent background, sRGB.
- Preferred structure: 1px ink or deep-tone contour around the main mass where it
  aids separation; optional 2–3 tone fills; highlights cluster in 1–2 px patches.
- Faces: eyes 2–3 px wide with 1 px highlight or happy arc; mouth 2–4 px; blush
  coral/berry optional. Avoid facial detail finer than 1 px.
- No rectangular full-bleed background; optional simple backdrop shape only if it
  improves contrast (e.g., a small teal/dusk blob behind a pale subject).
- Copying references is forbidden; references inform only general craft.

## Animation Rules (Selective)

Animate only when motion adds charm or meaning (particles, gentle bob, twinkle,
pulse, reveal). Target 6–8 frames, 16x16 GIF, infinite loop, transparent, 4–8 colors
from Hearthlight 16, total loop ~1.4–2.4 s. Frame delays 160–300 ms; use a deliberate
longer hold sparingly (references use one expressive pause). Motion should be a 1 px
shift or 2–3 step cycle with seamless first/last frames; no flashing, no clutter, no
more than one moving idea per icon. Static icons remain the default.

## Pilot Set (3–5 Different Themes)

Generated from the finalized playlist as direction tests, not final associations:

1. **Send Me On My Way** (Rusted Root, opener/journey) — golden winding path over
   green hills toward a rising sun; hopeful motion.
2. **Walking on Sunshine** (Katrina and the Waves, sunny classic) — beaming golden
   sun with rounded rays and a small aqua cloud; instant high-contrast joy.
3. **Chattermax** (The Bluey Music Team, playful novelty) — original generic wind-up
   toy robot face with music note; energetic, funny, non-copyrighted interpretation.
4. **Baby Beluga** (Raffi, wind-down lullaby) — chubby sky-blue/cream baby beluga with
   heart-shaped spout; gentle and cozy.
5. **Electric Love** (BØRNS, pop energy) — chunky coral heart with cyan lightning
   bolt and two tiny yellow sparks; bold pop silhouette.

Approval gate: review native-size and enlarged nearest-neighbor preview sheet before
generating the remaining 43 track icons and playlist cover.

## Planned Artwork Output Structure

```text
output/artwork/
  reference_audit/           # catalog + contact sheets (ignored, not committed)
  pilot/
    source/                  # high-res AI concept art (ignored)
    icons/                   # 16x16 RGBA PNG pilot masters
    pilot_preview_sheet.png  # enlarged nearest-neighbor + native previews
  final/
    source/                  # high-res concept art for all 48 + playlist cover
    icons/
      01_<slug>.png ... 48_<slug>.png
      playlist_cover.png
    animated/                # optional selective animated GIFs
    sheets/                  # review sheets (native + enlarged)
  reports/                   # validation, palette, association reports
output/prepared/artwork/     # associated final set via `artwork set`
```

## Validation Checklist

- 16x16, PNG RGBA, transparent background, no pure black opaque pixels.
- Palette colors ⊆ Hearthlight 16 (verify programmatically against palette JSON).
- Readable silhouette at native 16x16 on dark and light backgrounds; no text.
- `python -m yoto_songbuilder artwork validate <path>` returns `Valid: YES` with
  no errors and no unexpected warnings (fully transparent/opaque/dimension/black).
- Animated (when used): 16x16 GIF, loop=0, expected frame count/timing, full decode,
  frame-to-frame loop seam check, transparent background, ≤8 colors.
- Associations recorded with source/license in `output/prepared/artwork/artwork.json`
  and CSV via `artwork set`; no binaries committed to Git.
