# Typography intelligence

## 1. Identify (and say how sure you are)

| Evidence | Confidence |
|---|---|
| `type.fontLinks` (Google/Adobe/Fontshare URL naming the family) or `fontFaces` with a recognisable file name | **Verified** |
| `loadedFonts` family name only (could be a self-hosted alias such as "Brand Sans") | Probable: check the glyphs |
| Screenshot only | **Estimated.** Name the closest match and describe the tells (a, g, R, Q, y shapes, terminals, contrast) |

Never state a commercial font's identity as fact from a screenshot.

## 2. Licensing

- **Authorised Recreation:** use the original font only if the user holds a **web** licence for it (desktop licences rarely cover web embedding). Record it in the asset register.
- **Original Design, or no licence:** use a licensable alternative. Google Fonts families are SIL OFL or Apache. Confirm on the family's page.
- Adobe Fonts only works while the user's Creative Cloud subscription is active. Note that in the register.

## 3. Choose the alternative by measurement

```bash
python3 scripts/font_match.py --url https://site.example                  # measures the page's own fonts
python3 scripts/font_match.py --reference "Söhne" --class-of "Söhne"      # commercial name → candidate class
python3 scripts/font_match.py --reference "Georgia" --candidates "Crimson Pro,Source Serif 4,Newsreader"
```

It measures in Chromium: x-height, cap height, ascender and descender, average width, serif structure (ink at the stroke ends) and **line wrapping** (lines for a standard paragraph at 18px in a 560px column). Candidates come from `references/font-alternatives.json` (starting points, not claimed equivalents) and are ranked by weighted difference.

Then **check by eye**: render the headline and a body paragraph in the top 2-3 candidates beside the reference screenshot. Character (warmth, quirks) matters as much as metrics.

## 4. Compensate for differences

| Difference | Compensation |
|---|---|
| x-height lower than the reference | Raise the font size slightly, or use `font-size-adjust: ex-height <ref ratio>` |
| Wider characters (more lines when wrapped) | Tighten tracking slightly (−0.005 to −0.01em on display sizes only), or adjust the measure (max-width in `ch`) |
| Different cap height in all-caps labels | Adjust size and letter-spacing together; check optical alignment with icons |
| Optical sizes | Use variable fonts with an `opsz` axis where they exist (Fraunces, Newsreader, Literata); set `font-optical-sizing: auto` |
| Fallback reflow (layout shift) | `@font-face { size-adjust; ascent-override; descent-override }` on a local fallback, matched to the web font |

Always re-check headline wrapping at 375, 390 and 430: alternatives most often break there.

## 5. Record it

In the Style Spec: `Display: Fraunces 400 (alt. for GT Sectra; x-height −2%, width +1%) [measured]`. In the asset register: family, source, licence.
