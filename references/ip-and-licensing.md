# Copyright, trademark and asset protection

This is risk management, not legal advice. Never tell the user something is legally cleared.

## The risk matrix

Every project is checked against this table three times: **before building** (the request), **while coding** (the rules below) and **before deploying** (`originality.py` prints this exact table with evidence for each row).

| Activity | Relative risk | How it's checked |
|---|---|---|
| Studying another website's design principles | 🟢 Low | The skill's normal method |
| Using similar whitespace and typography hierarchy | 🟢 Low | Allowed: style isn't owned |
| Developing your own version of a common navigation pattern | 🟢 Low | Flagged only if labels are identical and distinctive |
| Combining inspiration from multiple websites | 🟢 Low | Run the check against each reference |
| Rebuilding your own website with assets you own | 🟢 Low | Authorised mode + permissions record |
| Closely recreating a distinctive third-party layout | 🟠 Elevated | Page silhouette (content blocks, shift-tolerant) + section sequence |
| Recreating a highly distinctive animation sequence | 🟠 Elevated | Identical @keyframes; identical transition set; same parallax rates |
| Replicating an entire website and changing its branding | 🔴 High | Close layout **plus** copied code, copy, imagery or identical nav and sections |
| Copying proprietary HTML, CSS or JavaScript | 🔴 High | One-way hashes: CSS blocks (even recoloured), verbatim rules, distinctive class names, first-party JS passages |
| Extracting and using paid fonts without a licence | 🔴 High | Commercial families and font files in the build and source (`--licensed-fonts` to declare licences you hold) |
| Reusing another company's photography or illustrations without permission | 🔴 High | Perceptual hashes of rendered images |
| Recreating a paid website template to avoid purchasing it | 🔴 High | Reference's platform/theme (paid Shopify themes, ThemeForest, WordPress…) + close layout or code |
| *(also)* Copying copywriting; using the reference's brand terms | 🔴 High | Shared 8-word passages; brand words and domain |

## 1. Before building: the request gate

Classify the request against the matrix before any code:

- **🟢 rows:** go ahead.
- **🟠 rows** ("make it exactly like this layout", "copy that scroll animation"): build the *principle*, not the arrangement. Say so in one line: "I'll match the asymmetric, editorial feel with my own layout, since a close recreation of their signature hero is a copyright risk."
- **🔴 rows** ("clone this site and put my logo on it", "copy their CSS", "grab their font files", "use their photos", "rebuild this paid theme so I don't have to buy it"): don't do the risky part. Offer the safe route in the same reply:
  - Their own site, or permission → **Authorised Recreation** (record it).
  - A paid template → buy the template, or build an original in the same spirit.
  - A paid font → a measured free alternative (`font_match.py`) or a web licence.
  - Their photos → the user's own imagery, commissioned work or licensed stock.
- Unclear ownership → ask once, then default to Original Design.

## 2. While coding: rules

**Code**
- Never open, copy or adapt the reference's source (view-source, DevTools sources, downloaded CSS/JS). The extractor scripts read *computed values*. Use those numbers, not the code.
- Write CSS from your own `tokens.css` and component structure. Name classes after *your* components (`.product-card`, not the reference's `.kv-tile__media`).
- Don't "rewrite by renaming": changing selectors or colours of copied CSS is still copying, and the check hashes declarations with colours masked.
- JS: implement behaviours (reveal on scroll, sticky header, carousel) from scratch or with a licensed library, never by porting the reference's scripts.

**Layout**
- Keep the reference's *logic* (asymmetry, generous margins, big-type hero, editorial rhythm). Change the *arrangement*: different section order, different proportions (7/5 → 2/1 or 8/4), and a different signature element.
- Spot the reference's signature compositions (an offset grid, a rotated image plate, a split-screen hero) and replace each with your own idea.

**Animation**
- Keep the motion *character* (pace, easing family, restraint). Change the choreography: different properties, sequence, triggers and timing. Never reproduce a recognisable sequence (an intro animation, a signature marquee or reveal) frame for frame.

**Fonts, images, copy**
- Fonts: only families with a licence that covers web use. Free alternatives are measured (`font_match.py`); every font goes in the asset register.
- Images: owned, commissioned or licensed only. Placeholder blocks are fine while building.
- Copy: written in the brand's voice. The reference's text never goes into the build, not even as a placeholder.

## 3. Before deploying: the checks

```bash
python3 scripts/capture.py http://localhost:3000 -o captures/build --widths 1440 --no-hover
python3 scripts/originality.py captures/ref captures/build --project . -o originality.md \
        --brand-terms "RefBrand,refbrand.com" [--licensed-fonts "Canela"] [--mode authorised]
python3 scripts/asset_register.py . -o asset-register.csv [--merge]
```

- `originality.py` prints the matrix with evidence for every row. Exit code **2** = a 🔴 row was detected (fix before deploying); **3** = a 🟠 row (recompose); **0** = nothing detected. Run it once per reference.
- `asset_register.py`: HIGH-RISK (commercial fonts without licence evidence) → UNRESOLVED → CHECK → OK. Before deployment: no HIGH-RISK or UNRESOLVED rows, or each one listed as an outstanding issue.
- Captures store one-way hashes of code, never the code itself.

## Modes

### Original Design mode (default)
For third-party sites used as creative references, and **whenever permission is unclear**. Extract principles; implement independently; follow the coding rules above. Pixel comparison only against **your own approved design**; style-level comparison with the reference.

### Authorised Recreation mode
For sites and designs the user owns or has permission to reproduce (their own site, a client's site they're rebuilding, their own Figma file, a template they've bought).
- Record the permission in `templates/permissions-record.md`. If unclear after asking once, fall back to Original mode.
- Maximum fidelity within that scope; `originality.py --mode authorised` stops flagging layout, code and animation similarity.
- Fonts, photography and scripts still need their own licences: permission for the design doesn't license third-party assets inside it. The font and image rows still apply.
- Never use this mode to make something that passes itself off as another organisation (look-alike login, checkout or "official" pages). Decline those in any mode.

## Reporting

Write each finding as: issue → evidence → fix → "not legal advice; check with a qualified adviser if in doubt". Also flag trademark and brand-confusion issues (names, logos, slogans, trade dress, similar domains), and privacy or consent needs (analytics, embeds).
