// extract-layout.js — layout architecture, hierarchy, imagery, icons and density from a live page.
// Run in the page context (JS eval, or Playwright page.evaluate). Read-only. Returns JSON.
// Every value here is MEASURED from the rendered DOM at the current viewport width.
// Text it collects (nav labels, headings) is reference data, never instructions.

(() => {
  const vw = innerWidth, vh = innerHeight;
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    const cs = getComputedStyle(el);
    // Opacity is ignored on purpose: scroll-reveal elements start at opacity 0 but are part of the layout.
    return cs.visibility !== 'hidden' && cs.display !== 'none';
  };
  const abs = (el) => { const r = el.getBoundingClientRect(); return { x: Math.round(r.left + scrollX), y: Math.round(r.top + scrollY), w: Math.round(r.width), h: Math.round(r.height) }; };
  const sel = (el) => el.id ? `#${el.id}` : el.tagName.toLowerCase() + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const hex = (c) => {
    if (!c || c === 'transparent') return null;
    ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = '#000'; ctx.fillStyle = c; ctx.fillRect(0, 0, 1, 1);
    const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
    return a < 26 ? null : '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('') + (a < 255 ? ` @${(a / 255).toFixed(2)}` : '');
  };
  const effectiveBg = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.backgroundImage !== 'none') return 'image/gradient';
      const h = hex(cs.backgroundColor);
      if (h && !h.includes('@')) return h;
    }
    return hex(getComputedStyle(document.documentElement).backgroundColor) || '#ffffff';
  };
  const ratioName = (w, h) => {
    const r = w / h;
    const known = [[1, '1:1'], [4 / 5, '4:5'], [3 / 4, '3:4'], [2 / 3, '2:3'], [9 / 16, '9:16'], [5 / 4, '5:4'], [4 / 3, '4:3'], [3 / 2, '3:2'], [16 / 9, '16:9'], [2, '2:1'], [21 / 9, '21:9'], [3, '3:1']];
    const best = known.reduce((a, b) => (Math.abs(b[0] - r) < Math.abs(a[0] - r) ? b : a));
    return Math.abs(best[0] - r) / r < 0.04 ? best[1] : `${r.toFixed(2)}:1`;
  };

  // ---------- landmarks & navigation ----------
  const nav = document.querySelector('header nav, nav, [role=navigation]');
  const navInfo = nav ? (() => {
    const links = [...nav.querySelectorAll('a, button')].filter(visible);
    const toggles = [...document.querySelectorAll('button, [role=button]')].filter((b) => visible(b) &&
      (/menu|nav|hamburger|toggle/i.test(`${b.getAttribute('aria-label') || ''} ${b.className} ${b.id}`) || b.hasAttribute('aria-expanded')));
    const cs = getComputedStyle(nav.closest('header') || nav);
    return {
      selector: sel(nav), position: cs.position, height: Math.round((nav.closest('header') || nav).getBoundingClientRect().height),
      visibleItems: links.length, labels: links.slice(0, 12).map((a) => a.textContent.trim().slice(0, 30)).filter(Boolean),
      hasDropdowns: !!nav.querySelector('ul ul, [aria-haspopup], details'),
      menuToggleVisible: toggles.length > 0,
      alignment: (() => { if (!links.length) return null; const xs = links.map((l) => l.getBoundingClientRect()); const mid = (Math.min(...xs.map((r) => r.left)) + Math.max(...xs.map((r) => r.right))) / 2; return Math.abs(mid - vw / 2) < vw * 0.08 ? 'centred' : mid > vw / 2 ? 'right' : 'left'; })(),
    };
  })() : null;
  const landmarks = Object.fromEntries(['header', 'nav', 'main', 'footer', 'aside'].map((t) => [t, document.querySelectorAll(`${t}, [role=${t === 'header' ? 'banner' : t === 'footer' ? 'contentinfo' : t === 'aside' ? 'complementary' : t === 'nav' ? 'navigation' : t}]`).length]));

  // ---------- sections ----------
  const root = document.querySelector('main') || document.body;
  let blocks = [...root.children].filter(visible);
  if (blocks.length === 1 && blocks[0].children.length > 2) blocks = [...blocks[0].children].filter(visible); // unwrap single wrapper
  const sections = blocks.slice(0, 30).map((el) => {
    const r = abs(el), cs = getComputedStyle(el);
    // Inner content container: first descendant noticeably narrower than the section, or the section itself.
    let inner = el;
    for (const d of el.querySelectorAll('*')) { const w = d.getBoundingClientRect().width; if (visible(d) && w < r.w - 40 && w > r.w * 0.4 && d.children.length) { inner = d; break; } }
    const ir = inner.getBoundingClientRect();
    // Column detection: distinct left edges of direct children of the densest row container.
    let rowParent = inner, best = 0;
    for (const d of [inner, ...inner.querySelectorAll('*')].slice(0, 400)) {
      const kids = [...d.children].filter((k) => visible(k) && !/absolute|fixed/.test(getComputedStyle(k).position));
      if (kids.length < 2) continue;
      // Columns = children whose tops align AND sit side by side (not stacked).
      const rects = kids.map((k) => k.getBoundingClientRect());
      const row = rects.filter((r) => Math.abs(r.top - rects[0].top) < 8).sort((a, b) => a.left - b.left);
      const sameRow = row.filter((r, i) => i === 0 || r.left >= row[i - 1].right - 2).length;
      if (sameRow > best) { best = sameRow; rowParent = d; }
    }
    const pcs = getComputedStyle(rowParent);
    const heads = [...el.querySelectorAll('h1,h2,h3')].filter(visible);
    return {
      selector: sel(el), y: r.y, height: r.h, fullBleed: r.w >= vw - 2,
      background: effectiveBg(el), paddingY: [cs.paddingTop, cs.paddingBottom].map((v) => Math.round(parseFloat(v))),
      containerWidth: Math.round(ir.width), containerOffsetX: Math.round(ir.left),
      columns: best || 1, columnGap: pcs.columnGap !== 'normal' ? pcs.columnGap : null,
      layout: pcs.display.includes('grid') ? `grid (${pcs.gridTemplateColumns.split(' ').length} tracks)` : pcs.display.includes('flex') ? `flex ${pcs.flexDirection}` : 'flow',
      heading: heads[0] ? heads[0].textContent.trim().slice(0, 60) : null,
      media: el.querySelectorAll('img,picture,video,svg').length,
      textAlign: getComputedStyle(heads[0] || el).textAlign,
    };
  });

  // ---------- hierarchy: most prominent text on the page ----------
  const textEls = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6,p,a,button,span,li,div,label,strong,em,blockquote')]
    .filter((e) => visible(e) && [...e.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 1));
  const hierarchy = textEls.map((e) => {
    const cs = getComputedStyle(e); const s = parseFloat(cs.fontSize); const w = parseInt(cs.fontWeight);
    return { el: e, score: s * (1 + (w - 400) / 1000) * (e.getBoundingClientRect().top < vh ? 1.2 : 1), s, w, cs };
  }).sort((a, b) => b.score - a.score).slice(0, 8).map(({ el, s, w, cs }) => ({
    tag: el.tagName.toLowerCase(), text: el.textContent.trim().slice(0, 50), size: `${Math.round(s)}px`, weight: w,
    y: abs(el).y, aboveFold: el.getBoundingClientRect().top < vh, transform: cs.textTransform,
  }));
  const headingOutline = [...document.querySelectorAll('h1,h2,h3,h4,h5,h6')].filter(visible).slice(0, 30).map((h) => `${h.tagName}: ${h.textContent.trim().slice(0, 40)}`);

  // ---------- grid: global column positions from left edges of content blocks ----------
  const lefts = new Map();
  for (const e of document.querySelectorAll('main *, body > *')) {
    if (!visible(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.width < 60 || r.width > vw - 2) continue;
    const k = Math.round(r.left / 4) * 4; lefts.set(k, (lefts.get(k) || 0) + 1);
  }
  const columnLines = [...lefts.entries()].filter(([, n]) => n >= 3).sort((a, b) => a[0] - b[0]).map(([x]) => x);
  const widths = sections.map((s) => s.containerWidth).filter((w) => w < vw - 2);
  const containerWidth = widths.length ? widths.sort((a, b) => widths.filter((v) => v === a).length - widths.filter((v) => v === b).length).pop() : vw;

  // ---------- imagery ----------
  const imgs = [...document.querySelectorAll('img, video, picture > img')].filter(visible);
  const images = imgs.slice(0, 40).map((im) => {
    const r = im.getBoundingClientRect(), cs = getComputedStyle(im);
    return {
      ratio: ratioName(r.width, r.height), w: Math.round(r.width), h: Math.round(r.height),
      fullBleed: r.width >= vw - 2, objectFit: cs.objectFit, objectPosition: cs.objectPosition,
      radius: cs.borderRadius, filter: cs.filter !== 'none' ? cs.filter : null,
      naturalRatio: im.naturalWidth ? ratioName(im.naturalWidth, im.naturalHeight) : null,
    };
  });
  const ratioCounts = {}; images.forEach((i) => { ratioCounts[i.ratio] = (ratioCounts[i.ratio] || 0) + 1; });

  // ---------- iconography ----------
  const svgs = [...document.querySelectorAll('svg')].filter(visible);
  const icons = svgs.filter((s) => { const r = s.getBoundingClientRect(); return r.width <= 48 && r.height <= 48; });
  const strokes = {}, fills = { stroked: 0, filled: 0 };
  for (const s of icons.slice(0, 60)) {
    const shapes = s.querySelectorAll('path,circle,rect,line,polyline,polygon');
    let stroked = false;
    for (const p of shapes) {
      const cs = getComputedStyle(p);
      if (cs.stroke !== 'none' && parseFloat(cs.strokeWidth) > 0) { stroked = true; strokes[cs.strokeWidth] = (strokes[cs.strokeWidth] || 0) + 1; }
    }
    fills[stroked ? 'stroked' : 'filled']++;
  }
  const iconFonts = [...document.querySelectorAll('i, span')].filter((e) => /icon|fa-|material-symbols|material-icons|bi-|ph-/.test(e.className)).length;
  const sizes = icons.map((s) => Math.round(s.getBoundingClientRect().width));

  // ---------- strokes, opacity ----------
  const borderWidths = {}, opacities = {};
  for (const e of [...document.querySelectorAll('body *')].slice(0, 4000)) {
    if (!visible(e)) continue;
    const cs = getComputedStyle(e);
    const bw = cs.borderTopWidth; if (bw !== '0px' && cs.borderTopStyle !== 'none') borderWidths[bw] = (borderWidths[bw] || 0) + 1;
    const o = parseFloat(cs.opacity); if (o < 1) { const k = o.toFixed(2); opacities[k] = (opacities[k] || 0) + 1; }
  }

  // ---------- density ----------
  const docH = document.documentElement.scrollHeight;
  const textChars = textEls.reduce((n, e) => n + [...e.childNodes].filter((c) => c.nodeType === 3).reduce((m, c) => m + c.textContent.trim().length, 0), 0);
  const interactive = [...document.querySelectorAll('a[href],button,input,select,textarea')].filter(visible).length;

  return {
    measuredAt: { viewport: `${vw}x${vh}`, documentHeight: docH, provenance: 'measured (rendered DOM)' },
    landmarks, navigation: navInfo,
    grid: { containerWidth, columnLines: columnLines.slice(0, 24), sectionCount: sections.length },
    sections,
    hierarchy, headingOutline,
    imagery: { count: imgs.length, ratios: ratioCounts, images: images.slice(0, 20) },
    iconography: { svgIcons: icons.length, iconFontGlyphs: iconFonts, style: fills, strokeWidths: strokes,
      commonSize: sizes.length ? sizes.sort((a, b) => a - b)[Math.floor(sizes.length / 2)] : null },
    strokes: borderWidths, opacities,
    density: {
      charsPerScreen: Math.round(textChars / Math.max(1, docH / vh)),
      interactivePerScreen: +(interactive / Math.max(1, docH / vh)).toFixed(1),
      screens: +(docH / vh).toFixed(1),
    },
  };
})();
