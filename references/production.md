# Production readiness

## Pick the stack from the project, not habit

| Situation | Stack |
|---|---|
| Single page, microsite, prototype, or an artifact to share | Plain HTML/CSS/JS: one file or a small folder |
| Shopify store or theme section | **Shopify Liquid**: sections, blocks, settings schema, `image_url` + `image_tag` filters, theme check |
| App-like UI, lots of state, existing React codebase | React (Vite) |
| Content site with routing, SEO, server rendering, image optimisation | Next.js (App Router, `next/font`, `next/image`, metadata API) |
| The user's existing project | Its stack and conventions, always |

If unclear, ask once. If nobody answers, choose and state the reason in one line.

## Architecture

- **Tokens first:** `tokens.css` (custom properties) is the single source; Tailwind `theme.extend` or a JS theme reads from it, never duplicates it.
- **Components:** one per repeated pattern (Header, Hero, ProductCard, Section, Button…). Props/blocks for content, tokens for style. No one-off magic numbers; if a value repeats, it becomes a token.
- **Shopify:** each section is self-contained with a `{% schema %}`; settings for content the merchant edits; no hard-coded copy or product data; `{% render %}` snippets for repeated parts.
- **File layout:** `tokens.css`, `base.css` (reset, type), `components/`, `pages/` or `sections/`, `assets/`. Note it in the README.

## Checklist (every site)

| Area | Requirement |
|---|---|
| Semantic HTML | Landmarks (`header`, `nav`, `main`, `footer`), one h1, ordered headings, lists for lists, `button` for actions, `a` for navigation |
| Design tokens | Colour, type, space, radius, shadow and motion as custom properties |
| Images | AVIF/WebP with fallback, `srcset`/`sizes`, width/height or aspect-ratio, `loading="lazy"` below the fold, `fetchpriority="high"` on the hero (LCP) image, meaningful alt (empty for decoration) |
| Responsive | Composed at all 8 widths (`references/responsive.md`) |
| Accessibility (WCAG 2.2 AA) | Contrast 4.5:1 (3:1 large text and UI parts), visible focus (2.4.7), focus not obscured (2.4.11), targets ≥ 24×24 (2.5.8), labels on inputs, accessible names, skip link, `lang`, reduced motion, no keyboard traps, error messages tied to fields |
| Keyboard | Every action reachable and operable; logical order; menus close on Escape; focus returns to the trigger |
| SEO | Unique title (≤ 60 chars) and meta description, canonical, Open Graph image and title, favicon, sitemap and robots for multi-page sites, structured data where relevant (Product, Organization, Article) |
| Performance | Self-host or preconnect fonts, `font-display: swap` with metric-matched fallbacks, at most 2 families and about 4 font files, no render-blocking scripts, defer non-critical JS, CSS under about 50KB per page, LCP ≤ 2.5s and CLS ≤ 0.1 on mobile |
| Navigation and forms | Every link goes somewhere real (or is marked as a placeholder in the README); forms validate, show errors accessibly, have a working action (Netlify Forms, Formspree, Shopify contact, an API route) or a clearly documented placeholder |
| Cross-browser | Chromium plus Firefox and WebKit where installed (`verify.py --browsers chromium,firefox,webkit`); feature-detect newer CSS (`@supports`) |
| Docs | README: install, run, build, deploy (Netlify, Vercel, Shopify CLI `shopify theme push`), where tokens live, how to change content, known placeholders |

## Deliverable structure

```
project/
├── README.md               # install, run, deploy, content editing, placeholders
├── analysis.md             # visual analysis with provenance tags
├── style-spec.md
├── tokens.css
├── asset-register.csv
├── src/ or sections/ …
└── verify/                 # verify.py iterations (keep the last one)
```
