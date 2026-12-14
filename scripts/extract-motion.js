// extract-motion.js — motion & interaction evidence from a live page.
// Run in the page context; it returns a Promise of JSON (Playwright page.evaluate awaits it).
// It scrolls the page from top to bottom and back to observe scroll behaviour, then restores
// the scroll position. It changes nothing else.
//
// Provenance labels in the output:
//   declared  = read from CSS / the animation API (what the site says it does)
//   observed  = actually seen changing while this script scrolled the page
// Hover, page transitions and gestures need a real pointer: capture.py --hover observes hovers.

(async () => {
  const STEPS = 14, SETTLE = 180, MAX_TRACK = 150;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const sel = (el) => el.id ? `#${el.id}` : el.tagName.toLowerCase() + (typeof el.className === 'string' && el.className.trim() ? '.' + el.className.trim().split(/\s+/).slice(0, 2).join('.') : '');
  const visibleBox = (el) => { const r = el.getBoundingClientRect(); return r.width > 4 && r.height > 4; };

  // ---------- declared: CSS keyframes, transitions, reduced-motion support ----------
  const keyframes = [], animationDecls = [], reducedMotionRules = [], scrollDriven = [];
  let unreadable = 0;
  for (const sheet of document.styleSheets) {
    let rules; try { rules = sheet.cssRules; } catch { unreadable++; continue; }
    const scan = (list, inReduced) => {
      for (const r of list) {
        if (r.type === 7) keyframes.push({ name: r.name, steps: [...r.cssRules].map((k) => `${k.keyText}{${k.style.cssText.slice(0, 80)}}`).slice(0, 4) });
        else if (r.type === 4) {
          const reduced = /prefers-reduced-motion/.test(r.conditionText || r.media.mediaText);
          if (reduced) reducedMotionRules.push((r.conditionText || r.media.mediaText) + ` (${r.cssRules.length} rules)`);
          scan(r.cssRules, reduced || inReduced);
        } else if (r.type === 1) {
          const s = r.style;
          if (!inReduced && s.animationName && s.animationName !== 'none')
            animationDecls.push({ selector: r.selectorText.slice(0, 80), animation: s.animation || `${s.animationName} ${s.animationDuration} ${s.animationTimingFunction}` });
          if (s.animationTimeline || s.getPropertyValue('view-timeline-name') || /scroll\(|view\(/.test(s.cssText)) scrollDriven.push(r.selectorText.slice(0, 80));
        } else if (r.cssRules) scan(r.cssRules, inReduced);
      }
    };
    scan(rules, false);
  }

  const running = (document.getAnimations ? document.getAnimations() : []).slice(0, 30).map((a) => {
    const t = a.effect && a.effect.getTiming ? a.effect.getTiming() : {};
    return { type: a.constructor.name, name: a.animationName || a.transitionProperty || a.id || null,
      target: a.effect && a.effect.target ? sel(a.effect.target) : null,
      duration: t.duration, delay: t.delay, easing: t.easing, iterations: t.iterations, provenance: 'declared' };
  });

  const transitions = new Map();
  for (const e of [...document.querySelectorAll('body *')].slice(0, 4000)) {
    const cs = getComputedStyle(e);
    if (!cs.transitionDuration || /^0s(, 0s)*$/.test(cs.transitionDuration)) continue;
    const k = `${cs.transitionProperty.split(',')[0]} ${cs.transitionDuration.split(',')[0]} ${cs.transitionTimingFunction.split(/,(?![^(]*\))/)[0]}`;
    transitions.set(k, (transitions.get(k) || 0) + 1);
  }

  // ---------- libraries & hooks (evidence of scroll/page animation systems) ----------
  const libs = {
    gsap: !!window.gsap, scrollTrigger: !!(window.ScrollTrigger || (window.gsap && window.gsap.plugins && window.gsap.plugins.scrollTrigger)),
    lenis: !!window.Lenis || document.documentElement.classList.contains('lenis'),
    locomotive: !!document.querySelector('[data-scroll-container]'),
    aos: !!document.querySelector('[data-aos]'), framerMotion: !!document.querySelector('[data-framer-appear-id],[data-projection-id]'),
    swiper: !!document.querySelector('.swiper'), barbaOrSwup: !!document.querySelector('[data-barba],[data-swup],#swup'),
    viewTransitions: !!document.startViewTransition && /view-transition/.test([...document.querySelectorAll('style')].map((s) => s.textContent).join(' ')),
    smoothScrollCSS: getComputedStyle(document.documentElement).scrollBehavior === 'smooth',
  };

  // ---------- observed: scroll through the page ----------
  const startY = scrollY;
  const docH = document.documentElement.scrollHeight, vh = innerHeight;
  const candidates = [...document.querySelectorAll('body *')].filter((e) => {
    if (!visibleBox(e)) return false;
    const cs = getComputedStyle(e);
    return e.children.length < 40 && (e.matches('h1,h2,h3,p,img,picture,video,section > *,[class*=card],[data-aos],[class*=reveal],[class*=fade],[class*=parallax]') ||
      cs.position === 'sticky' || cs.position === 'fixed' || cs.position === 'absolute' || cs.transform !== 'none' ||
      parseFloat(cs.opacity) < 1 || cs.willChange !== 'auto');
  }).slice(0, MAX_TRACK);
  const track = candidates.map((el) => ({ el, name: sel(el), samples: [] }));
  const positions = [];
  const maxY = Math.max(0, docH - vh);
  for (let i = 0; i <= STEPS; i++) {
    const y = Math.round((maxY * i) / STEPS);
    window.scrollTo(0, y); await sleep(SETTLE);
    positions.push(y);
    for (const t of track) {
      const cs = getComputedStyle(t.el); const r = t.el.getBoundingClientRect();
      t.samples.push({ y, top: r.top, opacity: parseFloat(cs.opacity), transform: cs.transform });
    }
  }
  window.scrollTo(0, startY);

  const sticky = [], reveals = [], parallax = [];
  for (const t of track) {
    const s = t.samples, cs = getComputedStyle(t.el);
    // Sticky/fixed: viewport-relative top stays constant while the page scrolls.
    const tops = s.map((p) => Math.round(p.top));
    if ((cs.position === 'sticky' || cs.position === 'fixed') && new Set(tops.slice(1)).size <= 2 && maxY > 50)
      sticky.push({ target: t.name, position: cs.position, top: cs.top, provenance: 'observed' });
    // Reveal: opacity or transform changes as the element enters the viewport.
    const ops = s.map((p) => p.opacity), trs = s.map((p) => p.transform);
    const opChange = Math.max(...ops) - Math.min(...ops);
    const trChanged = new Set(trs).size > 1;
    if ((opChange > 0.3 || trChanged) && cs.position !== 'fixed') {
      // Parallax: element moves at a different rate from the scroll.
      const moves = s.slice(1).map((p, i) => ({ dy: p.y - s[i].y, dt: p.top - s[i].top })).filter((m) => m.dy > 0 && Math.abs(m.dt) < vh * 2);
      const rates = moves.map((m) => -m.dt / m.dy).filter((r) => Number.isFinite(r));
      const avg = rates.length ? rates.reduce((a, b) => a + b, 0) / rates.length : 1;
      const steady = rates.length > 3 && trChanged && rates.filter((r) => Math.abs(r - avg) < 0.15).length / rates.length > 0.6;
      if (steady && Math.abs(avg - 1) > 0.08) parallax.push({ target: t.name, scrollRate: +avg.toFixed(2), provenance: 'observed' });
      else reveals.push({ target: t.name, opacityFrom: +Math.min(...ops).toFixed(2), opacityTo: +Math.max(...ops).toFixed(2),
        transformChanged: trChanged, transition: cs.transition.slice(0, 80), provenance: 'observed' });
    }
  }

  return {
    provenanceKey: { declared: 'read from CSS or the Web Animations API', observed: 'seen changing while scrolling the page' },
    declared: {
      keyframes: keyframes.slice(0, 15), animationRules: animationDecls.slice(0, 15), runningAnimations: running,
      transitions: [...transitions.entries()].sort((a, b) => b[1] - a[1]).slice(0, 10).map(([v, n]) => ({ value: v, count: n })),
      scrollDrivenCSS: scrollDriven.slice(0, 10),
      reducedMotionSupport: reducedMotionRules.length ? reducedMotionRules : 'none found',
      libraries: Object.fromEntries(Object.entries(libs).filter(([, v]) => v)),
      unreadableStylesheets: unreadable,
    },
    observed: { scrollSteps: positions.length, sticky, scrollReveals: reveals.slice(0, 15), parallax: parallax.slice(0, 10) },
    notObservable: 'Hover, focus, page transitions, loading sequence timing and touch gestures: use capture.py --hover, a screen recording (motion_from_video.py), or label them inferred.',
  };
})();
