# Automated visual verification and correction

## What to compare against

| Mode | Pixel-level target (`--target-dir`) | Style-level only (`--reference-dir`) |
|---|---|---|
| Original Design | **Your approved design**: a mockup the user approved, or the build version they signed off | The third-party reference (compare.py: palette, brightness, contrast, density, whitespace) |
| Authorised Recreation | The original site or design the user is authorised to recreate (`capture.py` of it) | Not needed |

Never drive pixel-match towards a third-party site in Original mode: that loop ends in a duplicate.

Approved design exports: name them `<width>-full.png` (for example `390-full.png`, `1440-full.png`) in one folder.

## The loop

```bash
python3 scripts/verify.py http://localhost:3000 --target-dir approved/ --reference-dir captures/ref -o verify/
# fix the top of the ranked list, then run again; repeat
```

1. **Render** at all 8 widths (full-page and viewport screenshots).
2. **Audit** each width (`audit.js`: responsive, accessibility, SEO, performance), walk the page with the **keyboard** at 390 and 1440 (real Tab presses; focus visibility checked by comparing focused and unfocused screenshots), and run **axe-core** if installed.
3. **Compare** with the target (`visual_diff.py`): SSIM, changed pixels before and after shift alignment, **shift transitions** (where content starts sitting higher or lower: root causes), and ranked regions labelled layout/spacing, typography, colour or imagery.
4. **Rank** everything in one list. Severity and visual impact decide priority; above-the-fold counts double. The order of fixes follows: layout and spacing shifts → typography → image positioning → colour → interactions.
5. **Correct** the top items. Fix root causes first: one shift transition often explains dozens of downstream differences.
6. **Re-render and compare:** run verify.py again. It writes `iteration-N/` and appends to `history.json`.
7. **Stop** when the status says **ACCEPTED** (defaults: no critical/high issues, SSIM ≥ 0.97 at every width; change with `--accept-ssim` / `--accept-max-high`) or **PLATEAU** (under 3% improvement two rounds running). At a plateau, report what's left. Don't keep polishing.

Useful files per iteration: `report.md` (ranked list, per-width table, what ran and what was skipped) · `diff-<w>/regions.png` (numbered boxes on the build) · `diff-<w>/overlay.png` (ghosting shows misalignment) · `diff-<w>/heatmap.png`.

## Quick depth (graphics, carousels)

`python3 scripts/compare.py reference.png output.png` → side-by-side image + palette, brightness, contrast, edges and whitespace verdicts + missing accents. Fix the weakest axis once, then deliver.

## Honesty rules

- The `score` is a weighted issue total, **not** an accuracy percentage. Don't convert it into one.
- SSIM and changed-pixel figures are measured; region categories are inferred hints.
- If Playwright or a browser is missing, say "visual verification not run: <reason>" and do a manual side-by-side check, labelled as such.
- Cross-browser results only exist for browsers that actually launched (`--browsers chromium,firefox,webkit`; verify.py lists the skipped ones with install commands).
