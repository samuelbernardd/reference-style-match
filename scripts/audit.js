// audit.js — responsive, accessibility, SEO and performance checks on a rendered page.
// Run in the page context; returns a Promise of JSON. Read-only.
// Checks are heuristics on the rendered page at the current viewport. They catch common
// failures but are no substitute for a full WCAG audit (verify.py adds axe-core when it's installed).
//
// Each issue: { id, severity: critical|high|medium|low, category, message, target, wcag? }

(async () => {
  const vw = innerWidth, vh = innerHeight;
  const issues = [];
  const add = (id, severity, category, message, target, wcag) => issues.push({ id, severity, category, message, target, ...(wcag ? { wcag } : {}) });
  const sel = (el) => { if (!el || !el.tagName) return ''; if (el.id) return `#${el.id}`; const c = typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : ''; return el.tagName.toLowerCase() + c; };
  const visible = (el) => { const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) return false; const cs = getComputedStyle(el); return cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity) > 0.05; };
  const all = [...document.querySelectorAll('body *')].filter(visible).slice(0, 6000);
  const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgba = (c) => { ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = '#000'; ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1); return [...ctx.getImageData(0, 0, 1, 1).data]; };
  const lum = ([r, g, b]) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const contrast = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + 0.05) / (y + 0.05); };
  const bgOf = (el) => {
    let layers = [];
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage !== 'none') return null; // text over image/gradient: can't verify from CSS alone
      const c = rgba(cs.backgroundColor);
      if (c[3] > 0) { layers.push(c); if (c[3] === 255) break; }
    }
    let base = [255, 255, 255];
    for (const c of layers.reverse()) { const a = c[3] / 255; base = base.map((v, i) => Math.round(c[i] * a + v * (1 - a))); }
    return base;
  };

  // ---------- responsive ----------
  const overflowX = document.documentElement.scrollWidth - vw;
  if (overflowX > 1) {
    const culprits = all.filter((e) => { const r = e.getBoundingClientRect(); return r.right > vw + 1 && getComputedStyle(e).position !== 'fixed'; })
      .filter((e) => !all.some((p) => p !== e && p.contains(e) && p.getBoundingClientRect().right > vw + 1 && p.children.length === 1)).slice(0, 5);
    add('horizontal-overflow', 'critical', 'responsive', `Page scrolls sideways by ${overflowX}px`, culprits.map(sel).join(', '));
  }
  for (const e of all) {
    const cs = getComputedStyle(e);
    const hasText = [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (hasText && (cs.overflow === 'hidden' || cs.overflowX === 'hidden' || cs.textOverflow === 'ellipsis') && e.scrollWidth > e.clientWidth + 2)
      add('text-clipped', 'high', 'responsive', 'Text is cut off horizontally', sel(e));
    if (hasText && parseFloat(cs.fontSize) < 12 && e.textContent.trim().length > 3)
      add('tiny-text', 'medium', 'responsive', `Text at ${cs.fontSize}`, sel(e));
  }
  // Awkward wrapping: a heading whose last line holds a single short word.
  for (const h of [...document.querySelectorAll('h1,h2,h3')].filter(visible)) {
    const range = document.createRange(); range.selectNodeContents(h);
    const lines = [...range.getClientRects()].reduce((acc, r) => { const last = acc[acc.length - 1]; if (!last || Math.abs(last.top - r.top) > 4) acc.push({ top: r.top, w: r.width }); else last.w += r.width; return acc; }, []);
    if (lines.length > 1 && lines[lines.length - 1].w < h.getBoundingClientRect().width * 0.18 && h.textContent.trim().split(/\s+/).length > 3)
      add('orphan-word', 'low', 'responsive', `Heading ends with a lone word on its last line (${lines.length} lines)`, sel(h));
  }
  // Inconsistent section spacing
  const secPads = [...document.querySelectorAll('main > *, body > section, main section')].filter(visible).map((s) => Math.round(parseFloat(getComputedStyle(s).paddingTop)));
  const distinct = [...new Set(secPads.filter((p) => p > 0))];
  if (distinct.length > 4) add('inconsistent-section-spacing', 'low', 'responsive', `${distinct.length} different section paddings: ${distinct.sort((a, b) => a - b).join(', ')}px`, 'sections');

  // ---------- images ----------
  for (const img of [...document.querySelectorAll('img')].filter(visible)) {
    const r = img.getBoundingClientRect(), cs = getComputedStyle(img);
    if (!img.hasAttribute('alt')) add('img-alt-missing', 'high', 'accessibility', 'Image has no alt attribute', sel(img) + ` ${img.currentSrc.split('/').pop().slice(0, 40)}`, '1.1.1');
    if (img.naturalWidth && cs.objectFit === 'fill') {
      const nr = img.naturalWidth / img.naturalHeight, rr = r.width / r.height;
      if (Math.abs(nr - rr) / nr > 0.04) add('img-distorted', 'high', 'visual', `Image stretched (natural ${nr.toFixed(2)}, shown ${rr.toFixed(2)})`, sel(img));
    }
    if (img.naturalWidth > r.width * devicePixelRatio * 2.2 && img.naturalWidth > 800)
      add('img-oversized', 'medium', 'performance', `Image ${img.naturalWidth}px wide shown at ${Math.round(r.width)}px`, img.currentSrc.split('/').pop().slice(0, 60));
    if (!img.getAttribute('width') && !img.getAttribute('height') && !cs.aspectRatio.includes('/'))
      add('img-no-dimensions', 'low', 'performance', 'No width/height or aspect-ratio (layout shift risk)', sel(img));
    if (r.top > vh * 1.5 && img.loading !== 'lazy') add('img-not-lazy', 'low', 'performance', 'Below-the-fold image without loading="lazy"', sel(img));
  }

  // ---------- accessibility ----------
  const interactive = [...document.querySelectorAll('a[href], button, input:not([type=hidden]), select, textarea, [role=button], [tabindex]:not([tabindex="-1"])')].filter(visible);
  for (const el of interactive) {
    const r = el.getBoundingClientRect();
    const inlineLink = el.tagName === 'A' && getComputedStyle(el).display === 'inline' && el.parentElement && /^(P|LI|SPAN|TD)$/.test(el.parentElement.tagName);
    if (!inlineLink && (r.width < 24 || r.height < 24)) add('target-size', 'high', 'accessibility', `Touch target ${Math.round(r.width)}×${Math.round(r.height)}px (min 24×24)`, sel(el), '2.5.8');
    const name = (el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') && document.getElementById(el.getAttribute('aria-labelledby'))?.textContent || el.textContent || el.getAttribute('title') || el.getAttribute('alt') || (el.querySelector('img[alt]') || {}).alt || '').trim();
    if (/^(A|BUTTON)$/.test(el.tagName) && !name) add('no-accessible-name', 'critical', 'accessibility', `${el.tagName.toLowerCase()} has no accessible name`, sel(el), '4.1.2');
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName) && !['submit', 'button', 'reset', 'image'].includes(el.type)) {
      const labelled = el.labels && el.labels.length || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.title;
      if (!labelled) add('input-no-label', 'critical', 'accessibility', `Form field without a label${el.placeholder ? ' (placeholder is not a label)' : ''}`, sel(el), '1.3.1');
    }
  }
  // Contrast (text over solid backgrounds only)
  const seen = new Set();
  for (const e of all) {
    if (seen.size > 600) break;
    if (![...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 1)) continue;
    const cs = getComputedStyle(e); const fg = rgba(cs.color); const bg = bgOf(e);
    if (!bg) continue;
    const fgBlend = fg.slice(0, 3).map((v, i) => Math.round(v * fg[3] / 255 + bg[i] * (1 - fg[3] / 255)));
    const ratio = contrast(fgBlend, bg); const size = parseFloat(cs.fontSize); const bold = parseInt(cs.fontWeight) >= 700;
    const large = size >= 24 || (size >= 18.66 && bold); const need = large ? 3 : 4.5;
    const key = `${cs.color}|${bg}|${large}`;
    if (ratio < need && !seen.has(key)) { seen.add(key); add('contrast', 'high', 'accessibility', `Contrast ${ratio.toFixed(2)}:1 (needs ${need}:1) ${cs.color} on rgb(${bg})`, sel(e), '1.4.3'); }
    seen.add(key);
  }
  // Structure
  const h1s = [...document.querySelectorAll('h1')].filter(visible);
  if (h1s.length === 0) add('no-h1', 'medium', 'seo', 'No visible h1', 'document');
  if (h1s.length > 1) add('multiple-h1', 'low', 'seo', `${h1s.length} h1 elements`, 'document');
  let prev = 0;
  for (const h of [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(visible)) {
    const lvl = +h.tagName[1];
    if (prev && lvl > prev + 1) add('heading-skip', 'medium', 'accessibility', `Heading jumps from h${prev} to h${lvl}`, sel(h), '1.3.1');
    prev = lvl;
  }
  if (!document.documentElement.lang) add('no-lang', 'high', 'accessibility', '<html> has no lang attribute', 'html', '3.1.1');
  if (!document.querySelector('main, [role=main]')) add('no-main', 'medium', 'accessibility', 'No <main> landmark', 'document', '1.3.1');
  if (!document.querySelector('a[href^="#"][class*=skip], a[href="#main"], a[href="#content"]') && interactive.length > 15)
    add('no-skip-link', 'low', 'accessibility', 'No skip-to-content link', 'document', '2.4.1');
  const animated = (document.getAnimations ? document.getAnimations().length : 0) > 0;
  let reducedRule = false;
  for (const s of document.styleSheets) { try { for (const r of s.cssRules) if (r.media && /prefers-reduced-motion/.test(r.media.mediaText)) reducedRule = true; } catch (e) {} }
  if (animated && !reducedRule) add('no-reduced-motion', 'medium', 'accessibility', 'Animations run but no prefers-reduced-motion rule found', 'stylesheets', '2.3.3');

  // ---------- SEO fundamentals ----------
  const meta = (n) => document.querySelector(`meta[name="${n}"], meta[property="${n}"]`)?.content;
  if (!document.title.trim()) add('no-title', 'high', 'seo', 'Missing <title>', 'head');
  else if (document.title.length > 65) add('long-title', 'low', 'seo', `Title is ${document.title.length} characters`, 'head');
  if (!meta('description')) add('no-meta-description', 'medium', 'seo', 'Missing meta description', 'head');
  if (!document.querySelector('meta[name=viewport]')) add('no-viewport-meta', 'critical', 'responsive', 'Missing viewport meta tag', 'head');
  if (!document.querySelector('link[rel=canonical]')) add('no-canonical', 'low', 'seo', 'No canonical link', 'head');
  if (!meta('og:title') || !meta('og:image')) add('no-open-graph', 'low', 'seo', 'Missing og:title / og:image (link previews)', 'head');
  if (!document.querySelector('link[rel~=icon]')) add('no-favicon', 'low', 'seo', 'No favicon', 'head');

  // ---------- performance (from the browser's own timing APIs) ----------
  const res = performance.getEntriesByType('resource');
  const nav = performance.getEntriesByType('navigation')[0];
  const bytes = res.reduce((n, r) => n + (r.transferSize || r.encodedBodySize || 0), 0) + (nav ? nav.transferSize || 0 : 0);
  const byType = {}; for (const r of res) { byType[r.initiatorType] = (byType[r.initiatorType] || 0) + (r.transferSize || r.encodedBodySize || 0); }
  const lcp = await new Promise((resolve) => { let v = null; try { new PerformanceObserver((l) => { const e = l.getEntries(); v = e[e.length - 1]; }).observe({ type: 'largest-contentful-paint', buffered: true }); } catch (e) {} setTimeout(() => resolve(v ? { ms: Math.round(v.startTime), element: sel(v.element) } : null), 300); });
  const cls = await new Promise((resolve) => { let s = 0; try { new PerformanceObserver((l) => { for (const e of l.getEntries()) if (!e.hadRecentInput) s += e.value; }).observe({ type: 'layout-shift', buffered: true }); } catch (e) {} setTimeout(() => resolve(+s.toFixed(3)), 300); });
  const fontsLoaded = [...document.fonts].filter((f) => f.status === 'loaded').length;
  if (bytes > 3e6) add('heavy-page', 'medium', 'performance', `Page transfers ${(bytes / 1e6).toFixed(1)} MB`, 'network');
  if (lcp && lcp.ms > 2500) add('slow-lcp', 'medium', 'performance', `Largest paint at ${lcp.ms}ms (target ≤2500ms; local runs are optimistic)`, lcp.element);
  if (cls > 0.1) add('layout-shift', 'medium', 'performance', `Cumulative layout shift ${cls} (target ≤0.1)`, 'page');
  if (fontsLoaded > 8) add('many-fonts', 'low', 'performance', `${fontsLoaded} font files loaded`, 'fonts');
  const blocking = [...document.querySelectorAll('head script[src]:not([async]):not([defer]):not([type=module])')].length;
  if (blocking) add('render-blocking-scripts', 'medium', 'performance', `${blocking} render-blocking script(s) in <head>`, 'head');

  const order = { critical: 0, high: 1, medium: 2, low: 3 };
  issues.sort((a, b) => order[a.severity] - order[b.severity]);
  const counts = issues.reduce((c, i) => { c[i.severity] = (c[i.severity] || 0) + 1; return c; }, {});
  return {
    viewport: `${vw}x${vh}`, counts, issues: issues.slice(0, 120),
    metrics: { transferKB: Math.round(bytes / 1024), requests: res.length + 1, byTypeKB: Object.fromEntries(Object.entries(byType).map(([k, v]) => [k, Math.round(v / 1024)])),
      lcp, cls, fontsLoaded, domNodes: document.getElementsByTagName('*').length },
    provenance: 'measured (rendered page, heuristic checks)',
  };
})();
