#!/usr/bin/env python3
"""originality.py: IP risk review of a build against a reference, as a 12-row risk matrix.

    python3 capture.py https://reference.example -o captures/ref
    python3 capture.py http://localhost:3000     -o captures/build --widths 1440 --no-hover
    python3 originality.py captures/ref captures/build --project . -o originality.md

Options:
    --project DIR        also scan the build's SOURCE files (CSS/JS/Liquid/JSX…) for copied code and fonts
    --mode authorised    the user owns or has permission for the reference (permissions-record.md):
                         layout, code and animation similarity are expected and not flagged
    --licensed-fonts "Canela,Söhne"   commercial fonts the user holds a WEB licence for
    --brand-terms "Kiln,kilnandvale.com"   reference brand words to look for in the build

Rows (activity → inherent risk). Each row is checked and gets a finding with evidence:
  🟢 Studying another website's design principles
  🟢 Using similar whitespace and typography hierarchy
  🟢 Developing your own version of a common navigation pattern
  🟢 Combining inspiration from multiple websites
  🟢 Rebuilding your own website with assets you own
  🟠 Closely recreating a distinctive third-party layout        page silhouette + section sequence
  🟠 Recreating a highly distinctive animation sequence          keyframes, transitions, parallax, reveals
  🔴 Replicating an entire website and changing its branding    layout + code/copy/images together
  🔴 Copying proprietary HTML, CSS or JavaScript                 one-way hashes of CSS blocks (incl. recoloured), rules, classes, JS
  🔴 Extracting and using paid fonts without a licence           commercial families and font files in build/project
  🔴 Reusing another company's photography or illustrations      perceptual hashes of rendered images
  🔴 Recreating a paid website template to avoid purchasing it   reference platform/theme + layout/code similarity
Plus: copied copywriting and the reference's brand terms.

Every signal is a MEASURED overlap; thresholds are documented below. This is a risk review,
not a legal opinion, and it can't prove anything is cleared. Exit codes: 2 = high-risk finding,
3 = elevated finding only, 0 = nothing detected.
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.parse

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _fingerprint as F  # noqa: E402
import _guard as guard  # noqa: E402
from _common import hamming  # noqa: E402

CODE_EXT = {".css", ".scss", ".sass", ".less", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".vue", ".svelte", ".liquid", ".html", ".htm"}
SKIP = {"node_modules", ".git", "dist", "build", ".next", ".cache", "captures", "verify", "coverage", "vendor"}

# Thresholds (tuned on the fixtures in tests/fixtures; conservative on purpose)
T = {
    "css_shared_min": 6, "css_shared_pct": 0.25,      # copied declaration blocks (recolour-insensitive)
    "css_rules_min": 4,                                 # verbatim selector+declarations
    "classes_min": 5, "classes_pct": 0.3,              # distinctive class names
    "js_min": 40, "js_pct": 0.15,                      # 20-token JS windows
    "silhouette_elevated": 0.80, "silhouette_high": 0.90,
    "structure_elevated": 0.6,
    "image_hamming": 8,
}


def load(d):
    d = pathlib.Path(d)

    def get(n):
        return json.loads((d / n).read_text()) if (d / n).exists() else None
    lay = get("layout-1440.json") or next((json.loads(p.read_text()) for p in sorted(d.glob("layout-*.json"))[::-1]), None)
    shot = d / "screens" / "1440-full.png"
    if not shot.exists():
        shots = sorted((d / "screens").glob("*-full.png"), key=lambda p: -int(p.name.split("-")[0])) if (d / "screens").exists() else []
        shot = shots[0] if shots else None
    fp = get("fingerprint.json") or {"images": []}
    if "text_shingles" not in fp:  # captures from older versions stored raw text
        fp["text_shingles"] = F.text_shingles(fp.get("text", ""))
        fp["word_hashes"] = F.word_hashes(fp.pop("text", ""))
    return {"dir": d, "fp": fp, "layout": lay, "tokens": get("tokens-1440.json"),
            "motion": get("motion.json"), "capture": get("capture.json") or {}, "shot": shot}


def silhouette(path, screens=3):
    """Layout silhouette: which parts of the page hold content blocks, on a coarse grid.

    Content = pixels that differ from the page's dominant background colour. Text lines and
    images are merged into blocks (morphological close), so different copy, colours or photos
    in the same arrangement still give the same silhouette. Different arrangements don't.
    """
    import cv2
    import numpy as np
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        return None
    # Full-page captures of pages with horizontal overflow are wider than the viewport:
    # crop to the viewport width (from the file name, e.g. 1440-full.png) so both align.
    m = re.match(r"(\d+)", pathlib.Path(path).name)
    if m and img.shape[1] > int(m.group(1)):
        img = img[:, : int(m.group(1))]
    w = 360
    img = cv2.resize(img, (w, max(1, int(img.shape[0] * w / img.shape[1]))), interpolation=cv2.INTER_AREA)
    img = img[: int(w * 900 / 1440 * screens)]
    q = (img // 16).reshape(-1, 3)
    vals, counts = np.unique(q, axis=0, return_counts=True)
    bg = vals[counts.argmax()].astype(np.int16) * 16 + 8
    ink = (np.abs(img.astype(np.int16) - bg).max(axis=2) > 28).astype(np.uint8)
    blocks = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 9)))
    return cv2.resize(blocks.astype(np.float32), (24, max(1, blocks.shape[0] // 5)), interpolation=cv2.INTER_AREA)


def silhouette_similarity(a, b, max_shift_frac=0.08):
    """Best correlation over small vertical offsets (a taller nav or headline shouldn't hide a cloned layout)."""
    import numpy as np
    if a is None or b is None:
        return None
    h = min(a.shape[0], b.shape[0])
    best = None
    for sft in range(-int(h * max_shift_frac), int(h * max_shift_frac) + 1):
        x = a[max(0, sft): h + min(0, sft)]
        y = b[max(0, -sft): h - max(0, sft)]
        n = min(len(x), len(y))
        if n < h * 0.8:
            continue
        x, y = x[:n].ravel(), y[:n].ravel()
        if x.std() < 1e-6 or y.std() < 1e-6:
            continue
        c = float(np.corrcoef(x, y)[0, 1])
        best = c if best is None else max(best, c)
    return best


def scan_project(root):
    parts, js, fonts_decl, font_files = [], set(), set(), set()
    root = pathlib.Path(root)
    for p in root.rglob("*"):
        if not p.is_file() or any(x in SKIP for x in p.relative_to(root).parts):
            continue
        ext = p.suffix.lower()
        if ext in {".woff", ".woff2", ".ttf", ".otf"}:
            font_files.add(p.name)
            continue
        if ext not in CODE_EXT or p.stat().st_size > 3_000_000 or F.LIB_URL.search(p.name):
            continue
        text = p.read_text(errors="ignore")
        if ext in {".css", ".scss", ".sass", ".less"}:
            parts.append(F.css_fingerprint(text))
        else:
            for css in re.findall(r"<style[^>]*>(.*?)</style>", text, re.S | re.I):
                parts.append(F.css_fingerprint(css))
            js |= F.js_fingerprint(re.sub(r"<style[^>]*>.*?</style>", "", text, flags=re.S | re.I) if ext in {".html", ".htm", ".liquid"} else text)
        fonts_decl |= {f.strip().strip("\"'") for f in re.findall(r"font-family\s*:\s*([^;,}]+)", text, re.I)}
        font_files |= set(re.findall(r"([\w\-. ]+\.(?:woff2?|ttf|otf))", text, re.I))
    return F.merge(parts + [{"js_shingles": js}]), fonts_decl, font_files


def commercial_fonts(families, files, licensed):
    lic = {x.strip().lower() for x in licensed}
    hits = set()
    for item in sorted(families):
        c = F.commercial_font(item, embedded=False)
        if c and c.lower() not in lic:
            hits.add(f"{c} (via '{item}')")
    for item in sorted(files):
        c = F.commercial_font(item, embedded=True)
        if c and c.lower() not in lic:
            hits.add(f"{c} (via '{item}')")
    return sorted(hits)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reference_capture")
    ap.add_argument("build_capture")
    ap.add_argument("-o", "--out", default="originality.md")
    ap.add_argument("--project", help="build source folder to scan for copied code and fonts")
    ap.add_argument("--mode", choices=["original", "authorised"], default="original")
    ap.add_argument("--licensed-fonts", default="")
    ap.add_argument("--brand-terms", default="")
    ap.add_argument("--json", action="store_true")
    guard.add_args(ap, remote=False)
    a = ap.parse_args()
    guard.accept_terms(a.accept_terms)
    perms = guard.load_permissions(a.permissions) if a.mode == "authorised" else None
    R, B = load(a.reference_capture), load(a.build_capture)
    authorised = a.mode == "authorised"
    ev = {}

    # ---------- signals ----------
    rs, bs = set(R["fp"]["text_shingles"]), set(B["fp"]["text_shingles"])
    shared_text = rs & bs
    text_pct = len(shared_text) / max(1, len(bs))

    img_matches = []
    for bi in B["fp"]["images"]:
        best = min(((hamming(bi["phash"], ri["phash"]), ri) for ri in R["fp"]["images"]), key=lambda t: t[0], default=None)
        if best and best[0] <= T["image_hamming"]:
            img_matches.append((best[0], bi, best[1]))

    rn = ((R["layout"] or {}).get("navigation") or {}).get("labels") or []
    bn = ((B["layout"] or {}).get("navigation") or {}).get("labels") or []
    nav_same = bool(rn) and [x.lower() for x in rn] == [x.lower() for x in bn]

    def sig(lay):
        return [(s["columns"], s["fullBleed"], round(s["height"] / 150)) for s in (lay or {}).get("sections", [])]
    rsig, bsig = sig(R["layout"]), sig(B["layout"])
    struct = sum(1 for x, y in zip(rsig, bsig) if x == y) / max(1, max(len(rsig), len(bsig))) if rsig and bsig else 0.0
    sil = silhouette_similarity(silhouette(R["shot"]) if R["shot"] else None, silhouette(B["shot"]) if B["shot"] else None)

    rc = F.from_json(R["fp"].get("code"))
    bc = F.from_json(B["fp"].get("code"))
    proj_fonts, proj_files = set(), set()
    if a.project:
        pc, proj_fonts, proj_files = scan_project(a.project)
        bc = F.merge([bc, pc])
    k = lambda n: (rc.get(n, set()) & bc.get(n, set()), bc.get(n, set()))  # noqa: E731
    css_sh, css_all = k("css_shapes")
    css_rules_sh, _ = k("css_rules")
    cls_sh, cls_all = k("classes")
    js_sh, js_all = k("js_shingles")
    kf_sh, _ = k("keyframes")
    code_hits = []
    if len(css_sh) >= T["css_shared_min"] and len(css_sh) / max(1, len(css_all)) >= T["css_shared_pct"]:
        code_hits.append(f"{len(css_sh)} of the build's {len(css_all)} CSS declaration blocks match the reference (colour-insensitive)")
    if len(css_rules_sh) >= T["css_rules_min"]:
        code_hits.append(f"{len(css_rules_sh)} CSS rules identical including selectors")
    if len(cls_sh) >= T["classes_min"] and len(cls_sh) / max(1, len(cls_all)) >= T["classes_pct"]:
        code_hits.append(f"{len(cls_sh)} distinctive class names reused: " + ", ".join(sorted(cls_sh)[:6]))
    if len(js_sh) >= T["js_min"] and len(js_sh) / max(1, len(js_all)) >= T["js_pct"]:
        code_hits.append(f"{len(js_sh)} matching JavaScript passages ({len(js_sh) / max(1, len(js_all)):.0%} of the build's first-party JS)")
    code_copied = bool(code_hits)

    # Motion
    def msig(m):
        if not m:
            return set(), [], 0
        tr = {t["value"] for t in m["declared"]["transitions"]}
        rates = sorted(round(p["scrollRate"], 1) for p in m["observed"]["parallax"])
        return tr, rates, len(m["observed"]["scrollReveals"])
    rtr, rpar, rrev = msig(R["motion"])
    btr, bpar, brev = msig(B["motion"])
    tr_j = len(rtr & btr) / max(1, len(rtr | btr)) if (rtr or btr) else 0
    anim_hits = []
    if kf_sh:
        anim_hits.append(f"{len(kf_sh)} @keyframes sequence(s) identical to the reference's")
    if rtr and tr_j >= 0.6 and len(rtr & btr) >= 2:
        anim_hits.append(f"{len(rtr & btr)} transition definitions identical (timing + easing), {tr_j:.0%} overlap")
    if rpar and rpar == bpar:
        anim_hits.append(f"same parallax scroll rates {rpar}")
    anim_distinctive = bool(kf_sh) or (len(anim_hits) >= 2)

    layout_close = sil is not None and ((sil >= T["silhouette_elevated"] and struct >= T["structure_elevated"]) or sil >= T["silhouette_high"])

    tmpl_desc, tmpl_paid = F.template_verdict(R["fp"].get("template"))

    fonts = commercial_fonts(set(B["fp"].get("fonts", {}).get("families", [])) | proj_fonts,
                             set(B["fp"].get("fonts", {}).get("files", [])) | proj_files,
                             [x for x in a.licensed_fonts.split(",") if x.strip()])

    url = R["capture"].get("url", "")
    host = urllib.parse.urlparse(url).hostname or ""
    terms = {t.strip().lower() for t in a.brand_terms.split(",") if t.strip()}
    base = host.replace("www.", "").split(".")[0] if host and host not in ("localhost", "127.0.0.1") else ""
    if len(base) > 3:
        terms.add(base)
    bwords = set(B["fp"].get("word_hashes") or [])
    brand_hits = sorted(t for t in terms if all(F.h(w) in bwords for w in re.findall(r"[a-z0-9']+", t)) and re.findall(r"[a-z0-9']+", t))

    whole_site = layout_close and (code_copied or text_pct > 0.3 or len(img_matches) >= 2 or (nav_same and len(rn) >= 4 and struct >= 0.8))

    ev = {"silhouette": None if sil is None else round(sil, 3), "structure": round(struct, 2), "textShared": len(shared_text),
          "textPct": round(text_pct, 3), "images": len(img_matches), "navSame": nav_same, "code": code_hits, "animation": anim_hits,
          "template": tmpl_desc, "templatePaid": tmpl_paid, "fonts": fonts, "brand": brand_hits}

    # ---------- matrix ----------
    G, O, Rr = "🟢 Low", "🟠 Elevated", "🔴 High"
    OK = "✅ not detected"
    rows = []

    def row(activity, inherent, detected, finding, fix=""):
        rows.append({"activity": activity, "inherent": inherent, "detected": detected, "finding": finding, "fix": fix})

    row("Studying another website's design principles", G, False, "Allowed: this is how the skill works (measured principles, not parts).")
    row("Using similar whitespace and typography hierarchy", G, False,
        "Allowed. Sharing a colour and type system is fine on its own (style isn't owned).")
    row("Developing your own version of a common navigation pattern", G, False,
        "Allowed." + (" Note: nav labels are identical, in the same order. Fine if generic, change if distinctive." if nav_same and len(rn) >= 4 else ""))
    row("Combining inspiration from multiple websites", G, False, "Allowed. Run this check against each reference.")
    row("Rebuilding your own website with assets you own", G, False,
        "Authorised mode: similarity to this reference is expected (keep permissions-record.md)." if authorised else "Not applicable (Original Design mode).")

    if authorised:
        row("Closely recreating a distinctive third-party layout", O, False, "Authorised mode: the reference is yours / permitted.")
        row("Recreating a highly distinctive animation sequence", O, False, "Authorised mode: the reference is yours / permitted.")
    else:
        row("Closely recreating a distinctive third-party layout", O, layout_close,
            (f"DETECTED: page silhouette {sil:.2f} similar, {struct:.0%} of sections in the same sequence." if layout_close else
             f"{OK} (silhouette {sil:.2f}, sections {struct:.0%})" if sil is not None else f"{OK} (no screenshots to compare)"),
            "Recompose: change section order and proportions, replace the signature element (hero arrangement, offset grid…) with your own.")
        row("Recreating a highly distinctive animation sequence", O, anim_distinctive,
            ("DETECTED: " + "; ".join(anim_hits)) if anim_distinctive else (OK + (f" ({'; '.join(anim_hits)})" if anim_hits else "")),
            "Keep the motion character (pace, easing family) but design your own choreography: different sequence, properties and triggers.")

    row("Replicating an entire website and changing its branding", Rr, whole_site and not authorised,
        ("DETECTED: close layout plus " + ", ".join(x for x in [
            "copied code" if code_copied else "", f"{text_pct:.0%} copied text" if text_pct > 0.3 else "",
            f"{len(img_matches)} matching images" if len(img_matches) >= 2 else "",
            "identical navigation and section sequence" if nav_same and struct >= 0.8 else ""] if x)) if whole_site and not authorised else
        ("Authorised mode." if authorised else OK),
        "Start again from the Style Spec: new composition, your own code, copy and imagery.")
    row("Copying proprietary HTML, CSS or JavaScript", Rr, code_copied and not authorised,
        ("DETECTED: " + "; ".join(code_hits)) if code_copied and not authorised else
        ("Authorised mode (check the permission covers code)." if authorised and code_copied else
         f"{OK} (CSS blocks shared {len(css_sh)}/{len(css_all)}, JS passages {len(js_sh)}, classes {len(cls_sh)})"),
        "Rewrite the matched CSS/JS from your tokens and your own component structure; rename nothing, write it fresh.")
    row("Extracting and using paid fonts without a licence", Rr, bool(fonts),
        ("DETECTED: commercial typeface(s) in the build: " + ", ".join(fonts) + ". Licence evidence needed (web licence).") if fonts else
        f"{OK}" + (f" (licensed: {a.licensed_fonts})" if a.licensed_fonts else ""),
        "Use a measured free alternative (font_match.py) or buy a web licence and pass --licensed-fonts.")
    row("Reusing another company's photography or illustrations without permission", Rr, bool(img_matches) and not authorised,
        (f"DETECTED: {len(img_matches)} rendered image(s) match reference images (hash distance ≤ {T['image_hamming']}/64): "
         + ", ".join(f"{m[1]['w']}×{m[1]['h']}" for m in img_matches[:4])) if img_matches and not authorised else
        (f"Authorised mode: {len(img_matches)} image(s) reused. Confirm the permission record's scope covers imagery "
         "and that any stock/third-party images are licensed." if img_matches else OK),
        "Replace with owned, commissioned or properly licensed imagery; record it in the asset register.")
    tmpl_risk = (not authorised) and tmpl_paid is not False and tmpl_desc and (layout_close or code_copied)
    row("Recreating a paid website template to avoid purchasing it", Rr, bool(tmpl_risk),
        (f"DETECTED: the reference is built on {tmpl_desc}" + (" (paid)" if tmpl_paid else " (licence status unknown)")
         + " and the build closely matches its layout/code.") if tmpl_risk else
        (f"{OK}. Reference platform: {tmpl_desc}" + (" (paid)." if tmpl_paid else ".") if tmpl_desc else f"{OK} (no template signature found)"),
        "If you want this template, buy it. Otherwise build an original composition.")

    extras = []
    if authorised and (shared_text or brand_hits):
        extras.append({"activity": "Reusing the site's copy and brand (authorised)", "detected": False,
                       "finding": f"{len(shared_text)} shared passages, brand terms {brand_hits or 'none'}: expected when rebuilding your own site. "
                                  "Confirm the permission record covers them.", "fix": ""})
    elif shared_text:
        extras.append({"activity": "Copying the reference's copywriting", "detected": True,
                       "finding": f"{len(shared_text)} identical 8-word passages ({text_pct:.0%} of the build's text). "
                                  "Search the build for sentences taken from the reference.",
                       "fix": "Rewrite in the brand's own voice."})
    if brand_hits and not authorised:
        extras.append({"activity": "Using the reference's brand terms", "detected": True, "finding": "Found: " + ", ".join(brand_hits),
                       "fix": "Remove them: brand confusion / trademark risk."})

    high = any(r["detected"] and r["inherent"] == Rr for r in rows) or any(e["detected"] for e in extras)
    elevated = any(r["detected"] and r["inherent"] == O for r in rows)
    verdict = "🔴 HIGH RISK: fix before deploying" if high else "🟠 ELEVATED: recompose before deploying" if elevated else "🟢 No risk signals detected"

    md = ["# IP risk review", "", f"**{verdict}**", "",
          f"Reference: `{a.reference_capture}` · Build: `{a.build_capture}`" + (f" · Source scanned: `{a.project}`" if a.project else "") + f" · Mode: {a.mode}", "",
          "| Activity | Relative risk | Finding |", "|---|---|---|"]
    for r in rows:
        md.append(f"| {r['activity']} | {r['inherent']} | {'**' + r['finding'] + '**' if r['detected'] else r['finding']} |")
    for e in extras:
        md.append(f"| {e['activity']} | {'🔴 High' if e['detected'] else '🟢 Low'} | {('**' + e['finding'] + '**') if e['detected'] else e['finding']} |")
    fixes = [r for r in rows if r["detected"]] + [e for e in extras if e["detected"]]
    if fixes:
        md += ["", "## Fix before deploying", ""] + [f"- **{r['activity']}**: {r['fix']}" for r in fixes]
    md += ["", "Signals are measured overlaps (hashes, perceptual image hashes, layout silhouettes, motion signatures).",
           "They show risk, not infringement, and passing this check isn't legal clearance. If in doubt, ask a qualified adviser."]
    md += ["", f"_Reference Style Match {guard.VERSION} · mode {a.mode}" + (f" · permission record {perms['sha256']}" if perms else "") + "_"]
    pathlib.Path(a.out).write_text("\n".join(md) + "\n")
    guard.log_run(pathlib.Path(a.out).resolve().parent, "originality", reference=str(a.reference_capture), build=str(a.build_capture),
              mode=a.mode, permission=perms, verdict=verdict)
    if a.json:
        print(json.dumps({"verdict": verdict, "rows": rows, "extras": extras, "evidence": ev}, indent=2, ensure_ascii=False))
    else:
        print("\n".join(md))
    sys.exit(2 if high else 3 if elevated else 0)


if __name__ == "__main__":
    main()
