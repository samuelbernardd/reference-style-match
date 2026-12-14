# Responsive design intelligence

## Test widths

**375 · 390 · 430 · 768 · 1024 · 1280 · 1440 · 1920.** `capture.py` and `verify.py` use these by default (heights: 812, 844, 932, 1024, 768, 800, 900, 1080; touch on for the phone widths).

## Learn the reference's responsive behaviour first

`captures/ref/summary.md` shows per width: page height, horizontal overflow, visible nav items, menu toggle, container width and columns per section. Look for:
- Where the nav collapses, and into what (drawer, full-screen, bottom bar)
- How columns step down (3 → 2 → 1, or 3 → 1 with horizontal scroll)
- Whether the container is fixed with margins or fluid with padding
- What happens to the hero (image crop, type size, order of text and image)

## Compose each breakpoint (don't shrink desktop)

- **Phones (375-430):** single focus per screen; thumb-reachable primary action; type scale compressed (heading-to-body ratio often drops from about 4× to about 2.2×); images re-cropped (`object-position`, `<picture>` art direction) rather than shrunk; spacing reduced about 40-50%, not 75%.
- **Tablet (768-1024):** a layout of its own, not stretched mobile: 2 columns where desktop has 3-4; nav often still collapsed at 768.
- **Desktop (1280-1440):** the reference's main composition.
- **Wide (1920):** cap line length and container width; let backgrounds and imagery bleed; don't scale type without limit.

## Techniques

- Fluid type and space: `clamp(min, preferred vw, max)` on display sizes and section spacing; body text stays fixed (16-18px), or nearly so.
- Breakpoints from the content (where the layout breaks), using the reference's breakpoints (tokens `layout.breakpoints`) as hints.
- `grid-template-columns: repeat(auto-fit, minmax(…, 1fr))` for card grids; container queries for components that live in several column widths.
- `text-wrap: balance` on headings, `pretty` on paragraphs; `max-width: 60-75ch` for body text.
- `aspect-ratio` on media; `srcset`/`sizes` so phones don't download desktop images.
- Touch targets at least 24×24 (WCAG 2.2 AA), ideally 44×44.

## What verify.py checks at every width

Horizontal overflow (and the elements causing it) · clipped text · text under 12px · lone-word last lines on headings · stretched images · touch target size · inconsistent section spacing · plus the visual diff against the target at that width.

Report responsive results as a width × issue table (verify.py's `report.md` has it). Don't sign off a width that wasn't rendered.
