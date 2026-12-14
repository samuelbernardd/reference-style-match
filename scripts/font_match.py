#!/usr/bin/env python3
"""font_match.py: measure a reference typeface and rank licensable alternatives by measurement.

    # Fonts as used on a live page (the page's own loaded fonts are measured there):
    python3 font_match.py --url https://example.com --candidates auto
    # A named font that's available locally or as a web font:
    python3 font_match.py --reference "Georgia" --candidates "Crimson Text,Libre Baskerville,DejaVu Serif" --local
    # A commercial name: candidates come from references/font-alternatives.json
    python3 font_match.py --reference "Söhne" --class-of "Söhne"

Each font is rendered in Chromium and measured (all MEASURED, at 100px):
  x-height, cap height, ascender, descender, average character width, and line wrapping
  (lines needed for a standard paragraph at 18px in a 560px column).
Candidates are ranked by weighted difference (x-height 35%, width 35%, cap 15%, wrap 15%),
with a penalty when serif structure differs (serifs detected from ink at the stroke ends).
Candidates load from Google Fonts unless --local is set (then system fonts only).
If a candidate fails to load, it's reported as unavailable, never scored.
"""
import argparse
import json
import pathlib
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import SCRIPTS  # noqa: E402
import _guard as G  # noqa: E402

PROBE = r"""async (families) => {
  await document.fonts.ready;
  const c = document.createElement('canvas').getContext('2d');
  const sample = 'The quick brown fox jumps over the lazy dog 0123456789 Hamburgefonstiv';
  const para = 'Good typography is invisible until it is wrong. Spacing, rhythm and proportion decide whether a page feels calm or crowded, expensive or improvised, and readers notice the result long before they notice the type.';
  const fallbackW = (fb) => { c.font = `100px ${fb}`; return c.measureText(sample).width; };
  const fbs = { mono: fallbackW('monospace'), serif: fallbackW('serif'), sans: fallbackW('sans-serif') };
  const out = {};
  for (const f of families) {
    try { await document.fonts.load(`100px "${f}"`, sample); } catch (e) {}
    const m = (s) => { c.font = `400px "${f}", monospace`; const r = c.measureText(s); return { width: r.width / 4, actualBoundingBoxAscent: r.actualBoundingBoxAscent / 4, actualBoundingBoxDescent: r.actualBoundingBoxDescent / 4 }; };
    const w = m(sample).width;
    c.font = `100px "${f}", serif`; const w2 = c.measureText(sample).width;
    const available = !(Math.abs(w - fbs.mono) < 0.5 && Math.abs(w2 - fbs.serif) < 0.5);
    const div = document.createElement('div');
    div.style.cssText = `font: 18px/1.5 "${f}", monospace; width: 560px; position: absolute; left: -9999px;`;
    div.textContent = para; document.body.appendChild(div);
    const lines = Math.round(div.getBoundingClientRect().height / 27); div.remove();
    // Serif detection: ink width of 'I' near the baseline vs at mid-height (serifs make the foot wider).
    const cv = document.createElement('canvas'); cv.width = 300; cv.height = 300; const g = cv.getContext('2d', { willReadFrequently: true });
    g.fillStyle = '#fff'; g.fillRect(0, 0, 300, 300); g.fillStyle = '#000'; g.font = `200px "${f}", monospace`; g.textBaseline = 'alphabetic'; g.fillText('I', 100, 250);
    const ink = (y) => { const d = g.getImageData(0, y, 300, 1).data; let n = 0; for (let i = 0; i < d.length; i += 4) if (d[i] < 128) n++; return n; };
    const capTop = 250 - Math.round(m('I').actualBoundingBoxAscent * 2);
    const foot = Math.max(ink(247), ink(246)), stem = ink(Math.round((capTop + 250) / 2));
    const serifRatio = stem ? +(foot / stem).toFixed(2) : null;
    out[f] = available ? {
      serif: serifRatio ? serifRatio > 1.35 : null, serifRatio,
      available, xHeight: +(m('x').actualBoundingBoxAscent / 100).toFixed(3), capHeight: +(m('H').actualBoundingBoxAscent / 100).toFixed(3),
      ascender: +(m('d').actualBoundingBoxAscent / 100).toFixed(3), descender: +(m('p').actualBoundingBoxDescent / 100).toFixed(3),
      avgCharWidth: +(w / sample.length / 100).toFixed(3), lines18at560: lines,
    } : { available: false };
  }
  return out;
}"""

USED_FONTS = r"""() => {
  const fams = new Map();
  for (const s of ['h1','h2','h3','p','a','button','li']) {
    const el = [...document.querySelectorAll(s)].find(e => e.getBoundingClientRect().width > 2);
    if (!el) continue;
    const f = getComputedStyle(el).fontFamily.split(',')[0].replace(/["']/g, '').trim();
    if (!fams.has(f)) fams.set(f, s);
  }
  return [...fams.entries()];
}"""


def score(ref, cand):
    d = (0.35 * abs(cand["xHeight"] - ref["xHeight"]) / ref["xHeight"]
         + 0.35 * abs(cand["avgCharWidth"] - ref["avgCharWidth"]) / ref["avgCharWidth"]
         + 0.15 * abs(cand["capHeight"] - ref["capHeight"]) / ref["capHeight"]
         + 0.15 * abs(cand["lines18at560"] - ref["lines18at560"]) / max(1, ref["lines18at560"])
         + (0.10 if cand.get("serif") != ref.get("serif") else 0))  # different serif structure
    return round(d * 100, 1)


def classify(ref):
    return "serif-like" if ref.get("serif") else "sans-like"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url")
    ap.add_argument("--reference", help="font family name to measure")
    ap.add_argument("--candidates", default="auto", help="comma list, or 'auto' (from font-alternatives.json)")
    ap.add_argument("--class-of", help="commercial font name or class name to pick candidates for")
    ap.add_argument("--local", action="store_true", help="don't load Google Fonts; use installed fonts only")
    ap.add_argument("--json", action="store_true")
    G.add_args(ap)
    a = ap.parse_args()
    G.accept_terms(a.accept_terms)
    perms = G.load_permissions(a.permissions) if a.permissions else None
    alts = json.loads((SCRIPTS.parent / "references" / "font-alternatives.json").read_text())

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page()
        refs = {}
        if a.url:
            G.access_check(page.context.request, a.url, perms)
            resp = page.goto(a.url, wait_until="load", timeout=45000)
            G.page_level_check(page, {"url": a.url, "local": G.is_local(a.url)}, perms, resp)
            used = page.evaluate(USED_FONTS)
            refs = page.evaluate(PROBE, [f for f, _ in used])
            roles = dict(used)
        elif a.reference:
            page.set_content("<html><head></head><body></body></html>")
            if not a.local:  # if it's a Google font, load it; otherwise it must be installed locally
                try:
                    page.add_style_tag(url="https://fonts.googleapis.com/css2?family=" + urllib.parse.quote_plus(a.reference) + "&display=block")
                except Exception:
                    pass
            refs = page.evaluate(PROBE, [a.reference])
            roles = {a.reference: "reference"}
        else:
            ap.error("give --url or --reference")

        report = []
        for fam, m in refs.items():
            if not m.get("available"):
                report.append({"reference": fam, "role": roles.get(fam), "error": "not measurable here (not loaded or not installed)"})
                continue
            key = a.class_of or fam
            cls = alts["commercial"].get(key) or (key if key in alts["classes"] else None)
            if a.candidates != "auto":
                cands = [c.strip() for c in a.candidates.split(",") if c.strip()]
            elif cls:
                cands = alts["classes"][cls]
            else:
                pool = ["transitional-serif", "garalde-serif", "didone-serif", "soft-display-serif"] if classify(m) == "serif-like" else ["neo-grotesque", "geometric-sans", "humanist-sans"]
                cands = list(dict.fromkeys(c for k in pool for c in alts["classes"][k]))
            cands = [c for c in cands if c.lower() != fam.lower()]
            cpage = b.new_page()
            cpage.set_content("<html><head></head><body></body></html>")
            if not a.local:
                q = "&".join("family=" + urllib.parse.quote_plus(c) for c in cands)
                try:
                    cpage.add_style_tag(url=f"https://fonts.googleapis.com/css2?{q}&display=block")
                except Exception:
                    pass
            cm = cpage.evaluate(PROBE, cands)
            cpage.close()
            ranked = sorted(
                [{"font": c, "difference": score(m, v), **v} for c, v in cm.items() if v.get("available")],
                key=lambda r: r["difference"])
            report.append({"reference": fam, "role": roles.get(fam), "class": cls or classify(m), "measured": m,
                           "ranked": ranked[:6], "unavailable": [c for c, v in cm.items() if not v.get("available")]})
        b.close()

    if a.json:
        print(json.dumps(report, indent=2))
        return
    for r in report:
        if "error" in r:
            print(f'{r["reference"]} ({r["role"]}): {r["error"]}')
            continue
        m = r["measured"]
        print(f'\n{r["reference"]}  [{r["role"]}]  x {m["xHeight"]}  cap {m["capHeight"]}  width {m["avgCharWidth"]}  lines {m["lines18at560"]}  ({r["class"]}, serif ratio {m["serifRatio"]})')
        for c in r["ranked"]:
            print(f'   {c["difference"]:5.1f}  {c["font"]:<24} x {c["xHeight"]}  cap {c["capHeight"]}  width {c["avgCharWidth"]}  lines {c["lines18at560"]}')
        if r["unavailable"]:
            print(f'   unavailable here: {", ".join(r["unavailable"])}')
    print("\nLower difference = closer. Measured in Chromium. Confirm each licence on the font's own page.")


if __name__ == "__main__":
    main()
