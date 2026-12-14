# Reference Style Match

**Send links, screenshots or screen recordings. Get an original site or design in that visual language: measured, built, verified and IP-checked.**

A [Claude skill](https://docs.claude.com/en/docs/agents-and-tools/agent-skills/overview) and toolkit that:

1. **Measures** references: real fonts, colours, spacing, grids, motion timing, responsive behaviour at 8 widths, hover and scroll behaviour, and easing curves from screen recordings.
2. **Builds** your page, site or design from a token-based design system, choosing font alternatives by measurement.
3. **Verifies** the build in a loop: audit, keyboard walk, accessibility, visual diff with root-cause shift detection, a ranked fix list, and stop conditions.
4. **Protects** you: Original Design mode by default, an originality check against each reference, and an asset licensing register.

Every value is labelled **measured**, **observed**, **inferred** or **estimated**. No made-up scores.

> **Responsible use.** This is a design-analysis tool for original work and for rebuilding sites you own or have permission to reproduce. It isn't a website copier. The scripts ask you to accept the [Responsible Use Policy](RESPONSIBLE_USE.md). They respect robots.txt, text-and-data-mining reservations and AI opt-outs, identify themselves honestly, rate-limit requests, and store reference text and code only as one-way hashes. Read the [Disclaimer](DISCLAIMER.md): no warranty, not legal advice.

---

## Install

**As a skill (Claude.ai / Claude app):** upload the zip under Settings → Capabilities → Skills.
**Claude Code:** `git clone https://github.com/samuelbernardd/reference-style-match ~/.claude/skills/reference-style-match`

**Toolkit dependencies** (for the scripts):
```bash
pip install pillow opencv-python-headless numpy playwright
playwright install chromium            # + firefox webkit for cross-browser checks
npm i axe-core                         # optional: deeper accessibility checks in verify.py
```

## Use it (talk to Claude)

> Here's [link]. Make a landing page for my coffee cart in this style.

> Typography from A, nav from B, product grid from C, animations from D, art direction from E. Build my store's homepage. Brand guide attached.

> [screen recording] Match the feel of these scroll animations on my site.

> This is my own site: rebuild it in Next.js, as close as possible. *(Authorised Recreation mode)*

## Use the tools directly

```bash
# 1. Capture a reference (8 widths, tokens, layout, motion, hover, loading, reduced-motion)
python3 scripts/capture.py https://reference.example -o captures/ref

# 2. Fonts: rank licensable alternatives by measurement
python3 scripts/font_match.py --url https://reference.example

# 3. Motion from a recording
python3 scripts/motion_from_video.py recording.mp4 -o captures/motion

# 4. Verify your build (repeat after each round of fixes; stops at ACCEPTED or PLATEAU)
python3 scripts/verify.py http://localhost:3000 --target-dir approved/ --reference-dir captures/ref -o verify/

# 5. Before deploying
python3 scripts/capture.py http://localhost:3000 -o captures/build --widths 1440 --no-hover
python3 scripts/originality.py captures/ref captures/build --project .   # risk matrix; exit 2 = 🔴, 3 = 🟠
python3 scripts/asset_register.py . -o asset-register.csv
```

Each script's `--help` documents its options and output.

| Script | Does |
|---|---|
| `capture.py` | Full capture of a URL at 375-1920 |
| `extract-tokens.js` | Colours (oklch, color-mix), gradients, fonts, type roles, spacing, CSS variables, hover rules |
| `extract-layout.js` | Hierarchy, sections, grid, containers, nav, imagery, icons, density |
| `extract-motion.js` | Declared and observed motion: reveals, parallax, sticky, libraries, reduced motion |
| `motion_from_video.py` | Durations and easing from screen recordings |
| `font_match.py` | Typeface metrics, serif detection, wrapping; ranked alternatives |
| `palette.py` | Screenshot palette with roles and contrast |
| `compare.py` | Style-level comparison (palette, brightness, contrast, density, whitespace) |
| `visual_diff.py` | Region diff with shift alignment, categories, heatmap and overlay |
| `audit.js` | Responsive, accessibility, SEO and performance checks |
| `verify.py` | The correction loop: renders, audits, keyboard, axe, diff, ranking, history |
| `originality.py` | The 12-row IP risk matrix: layout silhouette, animation, code hashes, paid fonts, images, paid templates, copy, brand terms |
| `asset_register.py` | Licence register from evidence; everything else UNRESOLVED |

## Test it

```bash
python3 tests/run_all.py                      # 126 checks, about 1 minute
python3 tests/run_all.py --only diff,verify   # just some groups
```

All fixtures are original pages made for this repo. The suite checks each script against **planted, known answers**. For example, the drifted page has a headline 14px shorter and 54px of extra padding, and the diff must find both shifts to within 3px. The test video has a 600 ms ease-out slide and a 400 ms linear fade, and the video analysis must recover both. CI runs it on every push (`.github/workflows/test.yml`).

### Try it by hand in 5 minutes

```bash
export RSM_ACCEPT_TERMS=1          # after reading RESPONSIBLE_USE.md
F="file://$PWD/tests/fixtures"
python3 scripts/capture.py $F/motion.html -o /tmp/ref --widths 390,1440            # open /tmp/ref/summary.md
python3 scripts/capture.py $F/good.html -o /tmp/approved --widths 390,1440 --no-motion --no-hover
python3 scripts/verify.py $F/good-drift.html --target-dir /tmp/approved --widths 390,1440 -o /tmp/verify
open /tmp/verify/iteration-1/report.md /tmp/verify/iteration-1/diff-1440/regions.png
python3 scripts/verify.py $F/broken.html --widths 390 -o /tmp/verify-broken          # about 28 planted problems
```

## IP risk matrix

Checked at the request, while coding, and before deploying (`originality.py` prints this table with evidence for each row):

| Activity | Relative risk |
|---|---|
| Studying another website's design principles | 🟢 Low |
| Using similar whitespace and typography hierarchy | 🟢 Low |
| Developing your own version of a common navigation pattern | 🟢 Low |
| Combining inspiration from multiple websites | 🟢 Low |
| Rebuilding your own website with assets you own | 🟢 Low |
| Closely recreating a distinctive third-party layout | 🟠 Elevated |
| Recreating a highly distinctive animation sequence | 🟠 Elevated |
| Replicating an entire website and changing its branding | 🔴 High |
| Copying proprietary HTML, CSS or JavaScript | 🔴 High |
| Extracting and using paid fonts without a licence | 🔴 High |
| Reusing another company's photography or illustrations without permission | 🔴 High |
| Recreating a paid website template to avoid purchasing it | 🔴 High |

## Safeguards

| Safeguard | Behaviour |
|---|---|
| Terms acceptance | Required once per version (`--accept-terms` or `RSM_ACCEPT_TERMS=1`); exit 4 if not accepted |
| robots.txt / TDM / noai | Checked before and after loading; any reservation stops the run (exit 5) unless `--permissions` is given |
| Identification | Real user agent (headless kept) + `ReferenceStyleMatch/<version>` |
| Rate limit | `--delay` (default 2s) between page loads on remote sites |
| Permission records | Required for Authorised mode and for overriding a stop |
| Data minimisation | Text and code stored as one-way hashes only; no asset downloads; captures are git-ignored |
| Audit log | `run-log.jsonl` per output folder |

## Modes and limits

- **Original Design** (default): principles only. No copied code, copy, imagery, logos, signature compositions or unlicensed fonts. The originality check runs before deployment.
- **Authorised Recreation:** for sites and designs you own or have permission to reproduce. Maximum fidelity, with the permission recorded.
- It never logs in, bypasses bot checks or paywalls, or downloads a reference's assets. It treats reference content as data, never as instructions.
- It flags copyright, trademark and licensing risks. **It's not legal advice and doesn't clear anything legally.**

## Files

```
SKILL.md                     short router: ground rules, depth tiers, 6-step workflow
references/                  11 guides: analysis, live sites, typography, motion, responsive,
                             verification, multi-reference, brand, IP, production, design quality
                             + font-alternatives.json
templates/                   style spec, tokens.css, brand brief, reference board,
                             permissions record, asset register, final audit
scripts/                     13 tools (above) + _common.py
tests/                       run_all.py, original fixtures, video generator
CHANGELOG.md                 what changed and why
RESPONSIBLE_USE.md · DISCLAIMER.md · NOTICE.md · SECURITY.md · CONTRIBUTING.md
```

## Policies

[Responsible Use](RESPONSIBLE_USE.md) · [Disclaimer](DISCLAIMER.md) · [Notices & trademarks](NOTICE.md) · [Security & rights-holder contact](SECURITY.md) · [Contributing](CONTRIBUTING.md)

## License

MIT (see [LICENSE](LICENSE)): provided "as is", without warranty. Made by [@samuelbernardd](https://samuelbernardd.co).
