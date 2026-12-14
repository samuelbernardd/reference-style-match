// extract-tokens.js — pull real design tokens from a live page.
//
// Run it in the page context. It returns a JSON object:
//   - Claude in Chrome / any browser tool with JS eval: paste the whole file as the script.
//   - Playwright:  const tokens = await page.evaluate(fs.readFileSync('extract-tokens.js', 'utf8'));
//   - DevTools console: paste, press Enter, then  copy(JSON.stringify($_, null, 2))
//
// Read-only: it inspects computed styles and stylesheets and changes nothing on the page.
// Handles modern colour syntax (oklch, lab, color-mix), gradients, open shadow DOM,
// CSS variables from any stylesheet (cross-origin included), and skips cookie/consent overlays.

(() => {
  const MAX_NODES = 5000;
  const OVERLAY_RE = /cookie|consent|gdpr|onetrust|cookiebot|cky-|usercentrics|didomi|privacy-banner|cc-window/i;

  // ---------- helpers ----------
  const ctx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const hexCache = new Map();
  // Any CSS colour string → "#rrggbb" (or "#rrggbb @a"); null if transparent/unparseable.
  const toHex = (c) => {
    if (!c || c === 'transparent' || c === 'none') return null;
    if (hexCache.has(c)) return hexCache.get(c);
    let out = null;
    const m = c.match(/^rgba?\(([^)]+)\)$/);
    if (m) {
      const [r, g, b, a = 1] = m[1].split(/[ ,/]+/).filter(Boolean).map(parseFloat);
      if (a >= 0.1) out = '#' + [r, g, b].map((v) => Math.round(v).toString(16).padStart(2, '0')).join('') + (a < 1 ? ` @${+a.toFixed(2)}` : '');
    } else {
      // oklch(), lab(), color(), color-mix() … let the canvas convert to sRGB.
      ctx.clearRect(0, 0, 1, 1);
      ctx.fillStyle = '#000'; ctx.fillStyle = c;
      ctx.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = ctx.getImageData(0, 0, 1, 1).data;
      if (a >= 26) out = '#' + [r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('') + (a < 255 ? ` @${+(a / 255).toFixed(2)}` : '');
    }
    hexCache.set(c, out);
    return out;
  };
  const COLOR_TOKEN = /(#[0-9a-f]{3,8}\b|(?:rgba?|hsla?|oklch|oklab|lab|lch|color|color-mix)\((?:[^()]|\([^()]*\))*\))/gi;
  const gradientStops = (bgImage) => (bgImage.match(COLOR_TOKEN) || []).map(toHex).filter(Boolean);

  const count = (map, key, w = 1) => { if (key != null && key !== '') map.set(key, (map.get(key) || 0) + w); };
  const top = (map, n = 12) => [...map.entries()].sort((a, b) => b[1] - a[1]).slice(0, n)
    .map(([value, weight]) => ({ value, weight: Math.round(weight) }));
  const px = (v) => {
    if (!v || v === 'normal' || v === 'none' || v === 'auto') return null;
    const n = parseFloat(v);
    return Number.isFinite(n) && n > 0 && v.endsWith('px') ? `${Math.round(n)}px` : null;
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2) return false;
    const cs = getComputedStyle(el);
    return cs.visibility !== 'hidden' && cs.display !== 'none' && parseFloat(cs.opacity) > 0.05;
  };
  const isOverlay = (el) => {
    const cs = getComputedStyle(el);
    if (cs.position !== 'fixed' && cs.position !== 'sticky') return false;
    const sig = `${el.id} ${el.className && el.className.baseVal !== undefined ? el.className.baseVal : el.className} ${el.getAttribute('aria-label') || ''}`;
    return OVERLAY_RE.test(sig) || (/cookie/i.test(el.textContent.slice(0, 400)) && el.textContent.length < 1500);
  };

  const inOverlay = (el) => { for (let e = el; e && e !== document.body; e = e.parentElement) if (isOverlay(e)) return true; return false; };

  // Walk the DOM, including open shadow roots; skip consent overlays.
  const nodes = [], skipped = [];
  const walk = (root) => {
    for (const el of root.children || []) {
      if (nodes.length >= MAX_NODES) return;
      if (isOverlay(el)) { skipped.push((el.id && `#${el.id}`) || el.tagName.toLowerCase()); continue; }
      if (visible(el)) nodes.push(el);
      if (el.shadowRoot) walk(el.shadowRoot);
      walk(el);
    }
  };
  nodes.push(document.documentElement);
  if (visible(document.body)) nodes.push(document.body);
  walk(document.body);

  // ---------- frequency maps ----------
  const textColors = new Map(), bgColors = new Map(), borderColors = new Map(), gradients = new Map();
  const families = new Map(), sizes = new Map(), weights = new Map();
  const radii = new Map(), shadows = new Map(), spacing = new Map(), transitions = new Map(), maxWidths = new Map();
  let imgArea = 0, textArea = 0;
  const imgTreatment = { radii: new Map(), filters: new Map(), objectFit: new Map() };

  for (const el of nodes) {
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    const area = Math.min(r.width * r.height, 1.5e6) / 1000; // weight by visual area
    const ownText = [...el.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent.trim()).join(' ');

    if (ownText.length > 1) {
      const len = ownText.length;
      textArea += area;
      count(textColors, toHex(cs.color), len);
      count(families, cs.fontFamily.split(',')[0].replace(/["']/g, '').trim(), len);
      count(sizes, px(cs.fontSize), len);
      count(weights, cs.fontWeight, len);
    }
    count(bgColors, toHex(cs.backgroundColor), area);
    if (cs.backgroundImage.includes('gradient')) {
      count(gradients, cs.backgroundImage.slice(0, 200), area);
      for (const stop of gradientStops(cs.backgroundImage)) count(bgColors, stop, area / 2);
    }
    if (parseFloat(cs.borderTopWidth) > 0) count(borderColors, toHex(cs.borderTopColor), 1);
    count(radii, px(cs.borderTopLeftRadius));
    if (cs.boxShadow !== 'none') count(shadows, cs.boxShadow);
    for (const p of ['paddingTop', 'paddingLeft', 'marginTop', 'marginBottom', 'gap', 'rowGap']) count(spacing, px(cs[p]));
    if (cs.transitionDuration && !/^0s(, 0s)*$/.test(cs.transitionDuration))
      count(transitions, `${cs.transitionDuration.split(',')[0]} ${cs.transitionTimingFunction.split(/,(?![^(]*\))/)[0]}`);
    const mw = px(cs.maxWidth); if (mw) count(maxWidths, mw);

    if (/^(IMG|PICTURE|VIDEO|CANVAS|svg)$/.test(el.tagName) || (cs.backgroundImage.includes('url(') && area > 20)) {
      imgArea += area;
      count(imgTreatment.radii, px(cs.borderTopLeftRadius) || '0px');
      if (cs.filter !== 'none') count(imgTreatment.filters, cs.filter);
      if (el.tagName === 'IMG') count(imgTreatment.objectFit, cs.objectFit);
    }
  }

  // ---------- type roles ----------
  const bodyFamily = getComputedStyle(document.body).fontFamily;
  const roles = {};
  for (const sel of ['h1', 'h2', 'h3', 'h4', 'p', 'a', 'button', 'nav a', 'small', 'li', 'label', 'input']) {
    const el = [...document.querySelectorAll(sel)].find((e) => visible(e) && !inOverlay(e));
    if (!el) continue;
    const cs = getComputedStyle(el);
    const size = parseFloat(cs.fontSize);
    const lh = cs.lineHeight === 'normal' ? 'normal' : +(parseFloat(cs.lineHeight) / size).toFixed(2);
    const ls = cs.letterSpacing === 'normal' ? 'normal' : `${+(parseFloat(cs.letterSpacing) / size).toFixed(3)}em`;
    roles[sel] = {
      family: cs.fontFamily, size: `${Math.round(size * 10) / 10}px`, weight: cs.fontWeight, lineHeight: lh,
      letterSpacing: ls, transform: cs.textTransform, color: toHex(cs.color),
      ...(sel === 'button' || sel === 'input' ? {
        bg: toHex(cs.backgroundColor), padding: cs.padding, radius: cs.borderRadius,
        border: cs.borderTopWidth !== '0px' ? `${cs.borderTopWidth} ${cs.borderTopStyle} ${toHex(cs.borderTopColor)}` : 'none',
        shadow: cs.boxShadow,
        // Browsers give form controls their own default font unless the site sets font: inherit.
        ...(cs.fontFamily !== bodyFamily && /^(Arial|system-ui|-apple-system)/.test(cs.fontFamily) && size < 14
          ? { note: 'likely browser default font, not a design choice' } : {}),
      } : {}),
    };
  }

  // ---------- scale ratio ----------
  const sizeVals = [...new Set([...sizes.keys()].map(parseFloat))].filter((v) => v >= 10).sort((a, b) => a - b);
  const steps = sizeVals.slice(1).map((v, i) => v / sizeVals[i]).filter((r) => r > 1.05 && r < 2);
  const geo = (arr) => (arr.length ? +Math.pow(arr.reduce((a, b) => a * b, 1), 1 / arr.length).toFixed(3) : null);
  const hSizes = ['h1', 'h2', 'h3', 'p'].map((s) => roles[s] && parseFloat(roles[s].size)).filter(Boolean);
  const headingRatio = roles.h1 && roles.p ? +(parseFloat(roles.h1.size) / parseFloat(roles.p.size)).toFixed(2) : null;

  // ---------- spacing base unit ----------
  const spVals = [];
  for (const [v, w] of spacing) for (let i = 0; i < w; i++) spVals.push(parseFloat(v));
  const baseUnit = [8, 6, 5, 4].find((u) => spVals.filter((v) => v % u === 0).length / (spVals.length || 1) >= 0.6) || null; // 60%: browser-default em margins add noise

  // ---------- CSS variables: computed on :root (works for cross-origin sheets too) ----------
  const rootCS = getComputedStyle(document.documentElement);
  const cssVariables = {};
  for (const prop of rootCS) {
    if (!prop.startsWith('--')) continue;
    const raw = rootCS.getPropertyValue(prop).trim();
    if (!raw || raw.length > 200) continue;
    const hex = /^(#|rgb|hsl|oklch|oklab|lab|lch|color)/i.test(raw) ? toHex(raw) : null;
    cssVariables[prop] = hex && hex !== raw ? `${raw}  → ${hex}` : raw;
    if (Object.keys(cssVariables).length >= 120) break;
  }

  // ---------- stylesheets: @font-face, breakpoints, hover/focus states ----------
  const fontFaces = [], breakpoints = new Set(), states = [], unreadableSheets = [];
  for (const sheet of document.styleSheets) {
    let rules;
    try { rules = sheet.cssRules; } catch { if (sheet.href) unreadableSheets.push(sheet.href); continue; }
    const scan = (list) => {
      for (const rule of list) {
        if (rule.type === 5) {
          fontFaces.push({ family: rule.style.getPropertyValue('font-family').replace(/["']/g, ''),
            weight: rule.style.getPropertyValue('font-weight'),
            src: (rule.style.getPropertyValue('src').match(/url\(["']?([^)"']+)/) || [])[1] });
        } else if (rule.type === 4) {
          ((rule.conditionText || rule.media.mediaText).match(/\d+(?:\.\d+)?(px|em|rem)/g) || []).forEach((b) => breakpoints.add(b));
          scan(rule.cssRules);
        } else if (rule.type === 1 && /:(hover|focus-visible|focus|active)\b/.test(rule.selectorText) && states.length < 20) {
          states.push({ selector: rule.selectorText.slice(0, 120), style: rule.style.cssText.slice(0, 200) });
        } else if (rule.cssRules) {
          scan(rule.cssRules); // @layer, @supports, nesting
        }
      }
    };
    scan(rules);
  }

  // Font sources: loaded faces + font service links (Google Fonts, Adobe/Typekit, Fontshare…)
  const loadedFonts = [...new Set([...document.fonts].filter((f) => f.status === 'loaded')
    .map((f) => `${f.family.replace(/["']/g, '')} ${f.weight}${f.style !== 'normal' ? ' ' + f.style : ''}`))];
  const fontLinks = [...document.querySelectorAll('link[href]')].map((l) => l.href)
    .filter((h) => /fonts\.googleapis|use\.typekit|fonts\.adobe|fontshare|fonts\.bunny|cloud\.typography|fast\.fonts/.test(h));

  return {
    url: location.href,
    viewport: `${innerWidth}x${innerHeight}`,
    scrolledHeight: document.documentElement.scrollHeight,
    colors: {
      text: top(textColors, 8), background: top(bgColors, 10), border: top(borderColors, 6),
      gradients: top(gradients, 4),
      mode: (() => { const bg = top(bgColors, 1)[0]?.value; if (!bg) return null;
        const [r, g, b] = [1, 3, 5].map((i) => parseInt(bg.slice(i, i + 2), 16));
        return 0.2126 * r + 0.7152 * g + 0.0722 * b < 100 ? 'dark' : 'light'; })(),
    },
    type: {
      families: top(families, 5), sizes: top(sizes, 12), weights: top(weights, 6),
      scaleRatio: geo(steps), headingToBodyRatio: headingRatio,
      roles, loadedFonts: loadedFonts.slice(0, 24), fontLinks, fontFaces: fontFaces.slice(0, 24),
    },
    layout: {
      maxWidths: top(maxWidths, 5), spacing: top(spacing, 14), baseUnit,
      breakpoints: [...breakpoints].sort((a, b) => parseFloat(a) - parseFloat(b)),
      imageToTextArea: textArea + imgArea ? `${Math.round((imgArea / (imgArea + textArea)) * 100)}:${Math.round((textArea / (imgArea + textArea)) * 100)}` : null,
    },
    imagery: { radii: top(imgTreatment.radii, 4), filters: top(imgTreatment.filters, 4), objectFit: top(imgTreatment.objectFit, 3) },
    details: { radii: top(radii, 6), shadows: top(shadows, 5), transitions: top(transitions, 5) },
    states,
    cssVariables,
    notes: {
      skippedOverlays: skipped.slice(0, 5),
      unreadableSheets: unreadableSheets.slice(0, 10), // variables above still include them; fetch these for hover rules if needed
      nodesScanned: nodes.length, truncated: nodes.length >= MAX_NODES,
      tip: document.documentElement.scrollHeight > innerHeight * 1.5 ? 'Scroll to the bottom and back before extracting if content lazy-loads.' : undefined,
    },
  };
})();
