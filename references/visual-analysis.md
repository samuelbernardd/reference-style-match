# Visual analysis

Do this before writing any code. The output is the **analysis** (kept in the project as `analysis.md`) and, distilled from it, the **Style Spec** (`templates/style-spec.md`).

## Provenance tags (mandatory)

| Tag | Meaning | Typical source |
|---|---|---|
| `[measured]` | Read from the rendered page or a file | extract-tokens.js, extract-layout.js, palette.py (exact pixels) |
| `[observed]` | Seen happening in a browser or recording | extract-motion.js scroll pass, capture.py hover, loading frames |
| `[inferred]` | Derived by analysis from pixels or video | motion_from_video.py easing fit, visual_diff categories |
| `[estimated]` | Judged by eye from an image | Font identity from a screenshot, grid from a static image |

If a value is estimated, say so in the same line: `h1 ≈ 64px [estimated from screenshot: cap height 46px at 1440 wide]`.

## Checklist: analyse and document each item

| Area | What to record | Primary source |
|---|---|---|
| Visual hierarchy | Top 5 elements by prominence, reading path, what the eye lands on first | layout `hierarchy`, screenshots |
| Layout architecture | Section sequence, hero type, content rhythm, repetition | layout `sections` |
| Grid & columns | Columns per section at each width, column lines, gutters | layout `grid`, `sections[].columns/columnGap` |
| Container widths | Max content width, offsets, full-bleed vs contained | layout `grid.containerWidth`, tokens `layout.maxWidths` |
| Margins & padding | Section padding (vertical), spacing scale, base unit | tokens `layout.spacing/baseUnit`, layout `sections[].paddingY` |
| Whitespace distribution | Dense vs airy; where whitespace pools | layout `density`, compare.py `whitespace` |
| Element positioning | Alignment (left/centred), asymmetry, overlaps, sticky elements | screenshots, layout `textAlign`, motion `sticky` |
| Typography & pairing | Families and roles, pairing logic (serif display + sans body …) | tokens `type.roles/families/fontLinks` |
| Size, weight, tracking, line height | Per role; scale ratio; heading-to-body ratio | tokens `type.roles`, `scaleRatio` |
| Colour values | Background, ink, accents, with **coverage share** | tokens `colors`, `cssVariables`, palette.py |
| Gradients, shadows, opacity | Exact definitions, where used | tokens `colors.gradients`, `details.shadows`, layout `opacities` |
| Radius & strokes | Radii by element type; border widths | tokens `details.radii`, layout `strokes` |
| Image ratios & cropping | Ratio distribution, object-fit/position, bleed, treatment (grade, grain, filter) | layout `imagery`, tokens `imagery` |
| Iconography | Count, stroked vs filled, stroke width, size, icon font vs SVG | layout `iconography` |
| Navigation structure | Items, alignment, dropdowns, mobile pattern (toggle, drawer, bottom bar) | layout `navigation` per width, capture summary |
| Visual density | Characters and interactive elements per screen, screens per page | layout `density` |
| Art direction & tone | 3 mood words, photographic style, the overall "who made this" | screenshots: always `[estimated]` |

## Reading extract-tokens.js output (order of trust)

1. `cssVariables`: the designer's own system (cross-origin sheets included, modern colours converted to hex). **If present, it beats frequency counts.**
2. `colors`: weighted by coverage. `mode` light/dark. `gradients`.
3. `type.roles`: what h1/p/button actually look like. Ignore any role with `note: likely browser default font`.
4. `type.fontLinks / loadedFonts / fontFaces`: real font sources.
5. `layout`, `imagery`, `details`, `states`: as named.
6. `notes`: skipped overlays, unreadable sheets, truncation. Mention them if they matter.

## From a screenshot only

- Run `palette.py shot.png` (with `--crop l,t,r,b` if photo-heavy). Hex values are measured pixels. Which colour plays which role is estimated.
- Type scale: measure cap heights in pixels. Headline ÷ body cap height ≈ the size ratio `[estimated]`.
- Grid: measure left edges of aligned blocks; count columns `[estimated]`.
- Say in one line that the visual values are estimated and why (no live page).

## Style Spec rules

- 12 lines at most. Every line carries values *and* provenance.
- **Proportions, not pixels.** Record ratios (type scale, colour coverage, whitespace density) so the style survives a change of format.
- **Colour weighting is part of the style.** A 2% accent stays a 2% accent.
- **Adapting to a new format** (desktop site → 4:5 carousel, site → flyer): keep the hierarchy, rhythm and restraint and re-solve the composition.
- Use the user's content and brand. Where there's none, write tight, plausible placeholder copy in the reference's tone, never lorem ipsum, and never the reference's own copy.
