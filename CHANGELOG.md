# Changelog

## 3.2.0: responsible-use guardrails and author protection

**Enforced in code** (`scripts/_guard.py`):
- **Terms acceptance:** scripts that touch websites require accepting RESPONSIBLE_USE.md once per version (interactive, `--accept-terms`, or `RSM_ACCEPT_TERMS=1`); otherwise exit 4.
- **Site signals respected:** robots.txt (for `ReferenceStyleMatch` and `*`), TDMRep (`/.well-known/tdmrep.json`), `<meta name="tdm-reservation">`, and `noai`/`noimageai` in robots meta tags or `X-Robots-Tag`. Any of these stops the run (exit 5) with an explanation, unless a valid permission record is supplied.
- **Honest identification:** the real browser user agent (headless marker kept) plus `ReferenceStyleMatch/<version>`.
- **Rate limiting:** `--delay` (default 2s) between page loads on remote sites.
- **Permission records required:** Authorised mode (`originality.py`, `verify.py`) and overriding a stop need a filled-in `permissions-record.md`. Unfilled templates are rejected. Reports cite the record's hash.
- **Data minimisation:** reference visible text is now stored only as one-way hashes (8-word windows and single words). Code was already hash-only. No reference text, code or assets are kept.
- **Audit log:** `run-log.jsonl` in each output folder (tool, version, URL, access checks, mode, permission).
- **Authorised mode** no longer flags reuse of your own copy, images or brand; paid fonts are still flagged.

**Author-protection documents:** RESPONSIBLE_USE.md (intended and prohibited uses, safeguards, user responsibility), DISCLAIMER.md (no warranty, no legal advice, limitation of liability, AI output), NOTICE.md (trademarks, fictional fixtures, font-alternatives wording), SECURITY.md (security, rights-holder and misuse contact), CONTRIBUTING.md (no third-party material, no weakened safeguards, DCO sign-off), `.gitignore` (captures never committed), issue and PR templates. README repositioned around responsible use.

**Tests:** 107 → 126 (terms gate, each stop signal and its permission override, unfilled-template rejection, audit log, hash-only storage, honest UA, rate limit, Authorised-mode refusal without a record).

## 3.1.0: IP risk matrix

The 12-row risk matrix is now enforced at three points: the request (SKILL.md step 0), the code (coding rules in `references/ip-and-licensing.md`) and the deploy (`originality.py` prints the matrix with evidence for each row).

| Row | Now detected by |
|---|---|
| 🟠 Closely recreating a distinctive layout | Page **silhouette** (content blocks on a coarse grid; ignores text, colour and photos; tolerant of small vertical offsets) + section sequence. Clones score 0.88-0.99, unrelated pages ≤ 0.29 in the fixtures |
| 🟠 Recreating a distinctive animation sequence | Identical @keyframes bodies, identical transition sets, same parallax rates |
| 🔴 Replicating an entire site and rebranding it | Close layout **plus** copied code, copy, imagery or identical navigation and sections |
| 🔴 Copying proprietary HTML/CSS/JS | New `_fingerprint.py`: one-way hashes of CSS declaration blocks (**colour-masked**, so recoloured copies are still caught), verbatim rules, distinctive class names, and 20-token windows of first-party JS (survives reformatting; library files skipped). Captures store hashes only, never code. `--project` also scans the build's source |
| 🔴 Paid fonts without a licence | Commercial families and font files in the build and source; system fonts merely named in a CSS stack are ignored; `--licensed-fonts` declares licences held. `asset_register.py` marks them **HIGH-RISK** |
| 🔴 Someone else's photography or illustrations | Perceptual image hashes (as before) |
| 🔴 Recreating a paid template | Reference platform/theme detection (Shopify theme name and store ID with the free-theme list, WordPress theme, ThemeForest hints, Webflow, Framer, Wix, Squarespace) + close layout or code |

Also: `--mode authorised` stops flagging similarity to your own site while still checking fonts and images; exit codes 2 (🔴) and 3 (🟠); capture screenshots now freeze animations for repeatable comparisons. New fixtures: a reference studio site on a paid theme, a rebranded copycat, a fresh-code layout clone, an independent build and a paid-font project. Tests: 88 → 107.

## 3.0.0: analysis and development engine

A major upgrade from a style-matching skill into a measured analysis → build → verify workflow. **No existing functionality was removed.** Everything from 2.x still works the same way; the table at the end shows where each part now lives.

### New: brief items 01-13

| # | Area | What was added | Executable? |
|---|---|---|---|
| 01 | Visual analysis | `extract-layout.js`: hierarchy, sections, columns, container widths, padding, landmarks, navigation, image ratios and cropping, iconography (stroked/filled, stroke width, size), strokes, opacity, density. `references/visual-analysis.md`: a 17-area checklist and **mandatory provenance tags** (measured / observed / inferred / estimated) | Yes |
| 02 | Live website analysis | `capture.py`: one command captures a URL at 8 widths with screenshots, tokens, layout, motion, hover, loading frames, a reduced-motion pass, a responsive summary and originality fingerprints. Dismisses cookie banners only via an obvious "Accept". Downloads no assets, bypasses nothing. `references/live-site.md` sets the rules, including treating page content as untrusted | Yes |
| 03 | Typography | `font_match.py`: measures x-height, cap height, ascender and descender, width, **serif structure** and **line wrapping** in Chromium, and ranks licensable alternatives. `font-alternatives.json`: candidate classes plus common commercial names. `references/typography.md`: identification confidence, licensing, compensation (`font-size-adjust`, metric-matched fallbacks, optical sizes) | Yes |
| 04 | Motion and interaction | `extract-motion.js`: keyframes, transitions, running animations, scroll-driven CSS, reduced-motion rules, animation libraries, plus **observed** sticky, scroll reveals and parallax (with scroll rate). `capture.py --hover` observes real hover changes. `motion_from_video.py`: motion events, durations (±1 frame) and **easing fitted from a screen recording**, with a contact sheet | Yes |
| 05 | Responsive | 8 widths (375-1920) in capture and verify. `audit.js`: overflow culprits, clipped text, tiny text, orphaned heading words, stretched images, target size, inconsistent spacing. `references/responsive.md`: compose each breakpoint, don't shrink | Yes |
| 06 | Automated visual correction | `visual_diff.py`: SSIM, **shift-aware alignment** (finds where content starts sitting higher or lower, which is the root cause), ranked regions labelled layout/typography/colour/imagery, heatmap, overlay and annotated output. `verify.py`: render → audit → keyboard → axe-core → diff → rank → history, with **ACCEPTED / PLATEAU** stop conditions and honest ran/skipped lists | Yes |
| 07 | Multiple references | `templates/reference-board.md` and `references/multi-reference.md`: per-reference attributes, principle extraction (not parts), conflict resolution into one token system, an originality check against each reference | Workflow and templates |
| 08 | Brand | `templates/brand-brief.md` and `references/brand.md`: intake, order of precedence (brand → commercial → accessibility → reference), mapping brand colours onto reference roles | Workflow and templates |
| 09 | Copyright and assets | Two modes (Original Design default; Authorised Recreation with `templates/permissions-record.md`). `asset_register.py`: scans fonts, images, media, CDNs and npm, takes licences only from evidence, leaves the rest UNRESOLVED, and `--merge` keeps manual edits. `originality.py`: shared 8-word passages, perceptual-hash image matches, identical navigation, the same section sequence, brand terms and palette identity | Yes |
| 10 | Production readiness | `references/production.md`: stack selection (HTML, React, Next.js, Shopify Liquid), token-first architecture, a full checklist. `audit.js` covers semantic structure, SEO, performance (transfer, LCP, CLS, render-blocking scripts, oversized and lazy images). `verify.py --browsers` runs cross-browser checks | Partly (audits); build guidance |
| 11 | Design quality | `references/design-quality.md`: a table of default AI tendencies with "use only when" conditions, plus a self-check | Guidance |
| 12 | Final audit | `templates/final-audit.md`: 11 sections, each filled from a script output file | Template |
| 13 | Architecture | SKILL.md is now a short router (depth tiers, 6 steps, ground rules); 11 reference guides; 8 templates; 13 scripts; **88 regression checks** on original fixtures; CI | Yes |

### Weaknesses found beyond the brief (and fixed)

1. **Pixel-matching a third-party site drives duplication.** In Original mode, pixel targets are now *your approved design*. The reference only gets the style-level comparison.
2. **One-size workflow.** A full production audit for an Instagram carousel is overkill. New depth tiers (Quick, Standard, Full) keep simple jobs fast.
3. **Scroll-reveal content was invisible to layout analysis** (opacity 0 before reveal), so grids were misread. Layout now ignores opacity, and motion analysis runs on a fresh, unscrolled page load.
4. **Cascading diffs.** One taller element made everything below look "different". Shift alignment now isolates root causes (in the test it cut flagged pixels from 9.7% to 1.3% and found both planted shifts to within 1px).
5. **Focus checks fooled by zoomed mobile pages and looping animations.** Focus visibility is now tested with real Tab presses and frozen-animation screenshots.
6. **Prompt injection from reference pages.** All page content is explicitly data, never instructions.
7. **Adobe Fonts dependency.** Flagged in the register: it only works while the subscription is active.
8. **"Permission" with no record.** Authorised mode now writes down who granted what, and falls back to Original mode if unclear.
9. **Untestable claims.** Every script output carries provenance. The verify score is explicitly *not* an accuracy percentage. Skipped checks are listed with install commands.

### Where 2.x features live now

| 2.x feature | 3.0 location |
|---|---|
| Style Spec (12 lines, mood) | `templates/style-spec.md` (now with a provenance column) |
| Design tokens output | `templates/tokens.css` |
| extract-tokens.js (oklch, gradients, shadow DOM, CSS vars, overlays, hover rules) | Unchanged; also run by capture.py |
| palette.py (`--crop`, transparency, photo warning) | Unchanged |
| compare.py (style-level self-check) | Unchanged; also run by verify.py against `--reference-dir`; the Quick-depth check |
| Free font alternatives | Now measured by `font_match.py` |
| Proportions not pixels; adapting to a format; placeholder copy | `references/visual-analysis.md` |
| Accessibility contrast nudge | `references/production.md` + audit.js contrast check |
| Stay locked in / "more like the reference" / reset | SKILL.md |
| Short delivery | SKILL.md (scaled by depth) |
| Boundaries (no logos, copy, imagery; no look-alike brands) | `references/ip-and-licensing.md` (expanded into two modes) |

## 2.0.0
Fixed 11 issues in the original scripts: modern colour syntax, gradients, cookie overlays, cross-origin CSS variables, shadow DOM, browser default fonts, value noise, transparent PNGs, photo palettes, aspect-insensitive compare, near-white accents. Added a smoke test and CI.

## 1.0.0
SKILL.md with extract-tokens.js, palette.py and compare.py.
