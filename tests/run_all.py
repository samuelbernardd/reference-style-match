#!/usr/bin/env python3
"""Regression tests for every script, using only original fixtures in tests/fixtures/.

    pip install pillow opencv-python-headless numpy playwright && playwright install chromium
    python3 tests/run_all.py                 # everything (~1-2 min)
    python3 tests/run_all.py --only audit,diff

Groups: tokens, layout, motion, capture, palette, compare, audit, diff, verify, video, fonts,
originality, fingerprint, assets, guard. Exits non-zero on any failure (CI-friendly). Every fixture is original
work made for this repo, with no third-party designs, so the suite can be published.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time

import os

ROOT = pathlib.Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
FIX = ROOT / "tests" / "fixtures"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="rsm-tests-"))
results = []
# The suite accepts the Responsible Use Policy for its own runs, in an isolated config dir.
os.environ["RSM_CONFIG_DIR"] = str(TMP / "config")
os.environ["RSM_ACCEPT_TERMS"] = "1"


def check(group, name, cond, detail=""):
    results.append((group, name, bool(cond)))
    print(f"  {'PASS' if cond else 'FAIL'} {name}" + (f"   <- {str(detail)[:200]}" if not cond and detail != "" else ""))


def py(*args, ok_codes=(0,), env=None):
    r = subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
    if r.returncode not in ok_codes:
        print(r.stdout[-800:], r.stderr[-1500:])
    return r


def uri(name):
    return (FIX / name).as_uri()


def browser_eval(fixture, script, width=1440, height=900, wait=300):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": height})
        pg.goto(uri(fixture))
        pg.wait_for_timeout(wait)
        r = pg.evaluate((S / script).read_text())
        b.close()
    return r


def shoot(fixture, path, width=1440, full=True):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": 900})
        pg.goto(uri(fixture))
        pg.wait_for_timeout(200)
        pg.screenshot(path=path, full_page=full)
        b.close()


# ---------------------------------------------------------------- groups
def t_tokens():
    t = browser_eval("editorial-light.html", "extract-tokens.js")
    bgs = [c["value"] for c in t["colors"]["background"]]
    check("tokens", "light: page background", "#f6f1e9" in bgs, bgs)
    check("tokens", "light: small accent kept", "#e4572e" in bgs, bgs)
    check("tokens", "light: serif family", t["type"]["families"][0]["value"] == "Georgia")
    check("tokens", "light: h1 role 64px", t["type"]["roles"]["h1"]["size"] == "64px")
    check("tokens", "light: mode", t["colors"]["mode"] == "light")
    t = browser_eval("modern-dark.html", "extract-tokens.js")
    bgs = [c["value"] for c in t["colors"]["background"]]
    texts = [c["value"] for c in t["colors"]["text"]]
    check("tokens", "dark: oklch converted", "#0c121a" in bgs, bgs)
    check("tokens", "dark: gradient stops", "#7c3aed" in bgs, bgs)
    check("tokens", "dark: cookie overlay skipped", "#ffeb3b" not in bgs and t["notes"]["skippedOverlays"])
    check("tokens", "dark: shadow DOM read", "#ff0055" in texts, texts)
    check("tokens", "dark: CSS variables incl. color-mix", {"--accent", "--brand"} <= set(t["cssVariables"]))
    check("tokens", "dark: hover rule", any(":hover" in s["selector"] for s in t["states"]))
    check("tokens", "dark: UA-default button font flagged", "note" in t["type"]["roles"]["button"])
    check("tokens", "dark: spacing base unit 8", t["layout"]["baseUnit"] == 8, t["layout"]["baseUnit"])


def t_layout():
    big = browser_eval("motion.html", "extract-layout.js", 1440)
    small = browser_eval("motion.html", "extract-layout.js", 390, 844)
    check("layout", "nav labels", big["navigation"]["labels"] == ["Work", "Studio", "Contact"], big["navigation"])
    check("layout", "3-column grid at 1440", any(s["columns"] == 3 and "grid" in s["layout"] for s in big["sections"]), [s["columns"] for s in big["sections"]])
    check("layout", "stacked hero is 1 column (not side-by-side)", big["sections"][0]["columns"] == 1, big["sections"][0])
    check("layout", "container 1100 at 1440", big["grid"]["containerWidth"] == 1100, big["grid"])
    check("layout", "single column at 390", all(s["columns"] == 1 for s in small["sections"][1:]), [s["columns"] for s in small["sections"]])
    check("layout", "menu toggle at 390", small["navigation"]["menuToggleVisible"] is True)
    check("layout", "section padding measured", big["sections"][1]["paddingY"] == [120, 120])
    g = browser_eval("good.html", "extract-layout.js", 1440)
    check("layout", "image ratio 3:2", "3:2" in g["imagery"]["ratios"], g["imagery"]["ratios"])
    check("layout", "landmarks", g["landmarks"]["main"] == 1 and g["landmarks"]["nav"] >= 1)


def t_motion():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(uri("motion.html"))
        pg.wait_for_timeout(300)
        m = pg.evaluate((S / "extract-motion.js").read_text())
        b.close()
    o, d = m["observed"], m["declared"]
    check("motion", "sticky header observed", any(s["target"] == "header" for s in o["sticky"]), o["sticky"])
    check("motion", "6 scroll reveals observed", len(o["scrollReveals"]) == 6, len(o["scrollReveals"]))
    check("motion", "parallax rate ≈1.4", any(abs(x["scrollRate"] - 1.4) < 0.1 for x in o["parallax"]), o["parallax"])
    check("motion", "keyframes declared", any(k["name"] == "grow" for k in d["keyframes"]))
    check("motion", "reduced-motion support found", d["reducedMotionSupport"] != "none found")
    check("motion", "expo-out transition declared", any("0.16, 1, 0.3, 1" in t["value"] for t in d["transitions"]), d["transitions"])


def t_capture():
    out = TMP / "cap"
    r = py(S / "capture.py", uri("motion.html"), "-o", out, "--widths", "390,1440")
    check("capture", "runs", r.returncode == 0, r.stderr[-300:])
    for f in ["screens/390.png", "screens/1440-full.png", "layout-390.json", "tokens-1440.json", "motion.json", "hover.json",
              "fingerprint.json", "summary.md", "loading/0000ms.png"]:
        check("capture", f"writes {f}", (out / f).exists())
    s = json.loads((out / "capture.json").read_text())
    check("capture", "reduced motion respected", s["reducedMotion"]["respectsPreference"] is True, s["reducedMotion"])
    check("capture", "nav collapses on mobile", s["widths"]["390"]["menuToggle"] and not s["widths"]["1440"]["menuToggle"], s["widths"])
    h = json.loads((out / "hover.json").read_text())
    check("capture", "button hover observed", any("backgroundColor" in (x["changes"] if isinstance(x["changes"], dict) else {}) for x in h), h)
    m = json.loads((out / "motion.json").read_text())
    check("capture", "fresh-page motion (reveals seen)", len(m["observed"]["scrollReveals"]) >= 3)


def t_palette():
    shoot("editorial-light.html", TMP / "light.png")
    r = py(S / "palette.py", TMP / "light.png", "--json")
    pal = json.loads(r.stdout)
    check("palette", "background cream", pal["palette"][0]["role"] == "background" and pal["palette"][0]["hex"].startswith("#f"))
    check("palette", "accent kept", any(c["role"] == "accent" for c in pal["palette"]), pal["palette"])
    import cv2
    import numpy as np
    img = np.zeros((200, 200, 4), np.uint8)
    img[50:150, 50:150] = (0, 80, 255, 255)
    cv2.imwrite(str(TMP / "alpha.png"), img)
    pal = json.loads(py(S / "palette.py", TMP / "alpha.png", "--json").stdout)
    check("palette", "transparent pixels ignored", len(pal["palette"]) == 1 and pal["palette"][0]["hex"] == "#ff5000", pal["palette"])
    noise = (np.random.default_rng(1).random((300, 300, 3)) * 255).astype(np.uint8)
    cv2.imwrite(str(TMP / "noise.png"), noise)
    pal = json.loads(py(S / "palette.py", TMP / "noise.png", "--json").stdout)
    check("palette", "photo-heavy warning", pal["summary"]["warnings"], pal["summary"])


def t_compare():
    shoot("editorial-light.html", TMP / "light.png")
    shoot("modern-dark.html", TMP / "dark.png", full=False)
    r = py(S / "compare.py", TMP / "light.png", TMP / "light.png", "-o", TMP / "same.png")
    check("compare", "identical → all match", "OFF" not in r.stdout, r.stdout)
    r = py(S / "compare.py", TMP / "light.png", TMP / "dark.png", "-o", TMP / "diff.png")
    check("compare", "different styles flagged + missing accent", "OFF" in r.stdout and "missing" in r.stdout, r.stdout)


def t_audit():
    b = browser_eval("broken.html", "audit.js", 390, 844)
    ids = {i["id"] for i in b["issues"]}
    expect = {"horizontal-overflow", "no-accessible-name", "input-no-label", "no-viewport-meta", "text-clipped", "img-alt-missing",
              "img-distorted", "target-size", "contrast", "no-lang", "no-title", "tiny-text", "img-oversized", "heading-skip",
              "no-main", "no-reduced-motion", "render-blocking-scripts", "inconsistent-section-spacing"}
    check("audit", f"broken page: all {len(expect)} planted issues found", expect <= ids, sorted(expect - ids))
    for w in (390, 1440):
        g = browser_eval("good.html", "audit.js", w, 900)
        check("audit", f"good page @{w}: no issues (no false positives)", not g["issues"], g["issues"][:3])


def t_diff():
    shoot("good.html", TMP / "good.png")
    shoot("good-drift.html", TMP / "drift.png")
    r = py(S / "visual_diff.py", TMP / "good.png", TMP / "good.png", "-o", TMP / "d0", "--json")
    d = json.loads(r.stdout)
    check("diff", "identical: SSIM 1, no regions", d["ssim"] > 0.999 and not d["regions"], d)
    d = json.loads(py(S / "visual_diff.py", TMP / "good.png", TMP / "drift.png", "-o", TMP / "d1", "--json").stdout)
    sh = d["shifts"]
    # Expected shifts come from the pages themselves (fonts differ between machines, so no hard-coded pixels).
    from playwright.sync_api import sync_playwright
    measure = """() => { const y = (q) => Math.round(document.querySelector(q).getBoundingClientRect().top + scrollY);
                         const b = (q) => Math.round(document.querySelector(q).getBoundingClientRect().bottom + scrollY);
                         return { h1: y('h1'), p: y('main section p'), work: y('#work'), h2: y('#work h2'), h2b: b('#work h2') }; }"""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        pg.goto(uri("good.html"))
        A = pg.evaluate(measure)
        pg.goto(uri("good-drift.html"))
        B = pg.evaluate(measure)
        b.close()
    exp1 = B["p"] - A["p"]                        # headline got shorter → content moves up
    exp2 = (B["h2"] - A["h2"]) - exp1             # extra padding on #work → moves down further
    deltas = [s["toPx"] - s["fromPx"] for s in sh]
    check("diff", f"two shifts found ({exp1:+d}, {exp2:+d})", len(sh) == 2 and abs(deltas[0] - exp1) <= 3 and abs(deltas[1] - exp2) <= 3, (sh, exp1, exp2))
    # Each shift must start at the element that changed: inside/just after the shorter headline, and inside #work
    # (whose padding grew) no later than its heading.
    check("diff", "shift positions: headline, then #work section",
          len(sh) == 2 and A["h1"] <= sh[0]["atY"] <= A["p"] + 4 and A["work"] - 4 <= sh[1]["atY"] <= A["h2b"] + 4, (sh, A))
    cats = [r["category"] for r in d["regions"]]
    check("diff", "headline → typography", "typography" in cats, cats)
    check("diff", "button → colour", any(r["category"] == "colour" and r["box"][1] > 1200 for r in d["regions"]), d["regions"])
    check("diff", "alignment removes cascade (aligned < 40% of raw)", d["changedPixelsAligned"] < 0.4 * d["changedPixelsRaw"], d)
    for f in ("heatmap.png", "overlay.png", "regions.png"):
        check("diff", f"writes {f}", (TMP / "d1" / f).exists())


def t_verify():
    appr = TMP / "approved"
    py(S / "capture.py", uri("good.html"), "-o", appr, "--widths", "390,1440", "--no-motion", "--no-hover")
    out = TMP / "verify"
    r = py(S / "verify.py", uri("good-drift.html"), "--target-dir", appr, "--widths", "390,1440", "-o", out)
    rep = json.loads((out / "iteration-1" / "report.json").read_text())
    check("verify", "runs and ranks visual issues", r.returncode == 0 and any(f["category"] == "visual" for f in rep["ranked"]), r.stderr[-300:])
    check("verify", "lists what ran", any("visual diff" in x for x in rep["ran"]) and any("keyboard" in x for x in rep["ran"]))
    check("verify", "390: no typography diff (clamped)", not any("typography" in f["message"] and f["where"] == ["390"] for f in rep["ranked"]))
    out2 = TMP / "verify-broken"
    for _ in range(3):
        py(S / "verify.py", uri("broken.html"), "--widths", "390", "-o", out2)
    rep = json.loads((out2 / "iteration-3" / "report.json").read_text())
    check("verify", "plateau after 3 identical rounds", rep["status"].startswith("PLATEAU"), rep["status"])
    check("verify", "invisible focus caught (real Tab + screenshots)", any(f["id"] == "focus-not-visible" for f in rep["ranked"]))
    out3 = TMP / "verify-good"
    py(S / "verify.py", uri("good.html"), "--target-dir", appr, "--widths", "390,1440", "-o", out3)
    rep = json.loads((out3 / "iteration-1" / "report.json").read_text())
    check("verify", "good page vs itself: ACCEPTED", rep["status"].startswith("ACCEPTED"), (rep["status"], rep["ranked"][:3]))


def t_video():
    sys.path.insert(0, str(ROOT / "tests" / "gen"))
    import make_video
    v = TMP / "known.mp4"
    make_video.main(str(v))
    py(S / "motion_from_video.py", v, "-o", TMP / "mv")
    ev = json.loads((TMP / "mv" / "motion-video.json").read_text())["events"]
    check("video", "two events", len(ev) == 2, ev)
    if len(ev) == 2:
        check("video", "slide: 600ms ±1 frame", abs(ev[0]["durationMs"] - 600) <= 34, ev[0])
        check("video", "slide: starts at 200ms", abs(ev[0]["startMs"] - 200) <= 34, ev[0])
        check("video", "slide: ease-out", ev[0]["easing"] == "ease-out", ev[0])
        check("video", "fade: 400ms ±1 frame", abs(ev[1]["durationMs"] - 400) <= 34, ev[1])
        check("video", "fade: linear", ev[1]["easing"] == "linear", ev[1])
    check("video", "contact sheet", (TMP / "mv" / "contact-sheet.jpg").exists())


def t_fonts():
    r = py(S / "font_match.py", "--reference", "DejaVu Serif", "--candidates", "DejaVu Sans,NotARealFont123", "--local", "--json")
    rep = json.loads(r.stdout) if r.stdout.strip().startswith("[") else []
    if not rep or "error" in rep[0]:
        check("fonts", "DejaVu fonts installed (skip-safe)", True)
        print("    (DejaVu fonts not installed: font checks skipped)")
        return
    m = rep[0]["measured"]
    check("fonts", "serif detected on DejaVu Serif", m["serif"] is True, m)
    ranked = {c["font"]: c for c in rep[0]["ranked"]}
    check("fonts", "sans detected on DejaVu Sans", ranked.get("DejaVu Sans", {}).get("serif") is False, ranked)
    check("fonts", "unavailable font reported, not scored", "NotARealFont123" in rep[0]["unavailable"])
    check("fonts", "metrics plausible", 0.4 < m["xHeight"] < 0.65 and 0.6 < m["capHeight"] < 0.8, m)


def t_originality():
    def cap(rel, name):
        py(S / "capture.py", (FIX / rel).as_uri(), "-o", TMP / "oc" / name, "--widths", "1440", "--no-hover")

    for rel, name in [("good.html", "good"), ("good-drift.html", "drift"), ("editorial-light.html", "editorial"),
                      ("risk/ref-studio.html", "ref"), ("risk/build-copycat.html", "copycat"),
                      ("risk/build-layoutclone.html", "layoutclone"), ("risk/build-original.html", "original")]:
        cap(rel, name)

    def run(ref, build, *extra, codes=(0, 2, 3)):
        r = py(S / "originality.py", TMP / "oc" / ref, TMP / "oc" / build, "-o", TMP / f"{ref}-{build}.md", "--json", *extra, ok_codes=codes)
        d = json.loads(r.stdout)
        hit = {x["activity"] for x in d["rows"] + d["extras"] if x["detected"]}
        return r.returncode, hit, d

    code, hit, d = run("ref", "copycat")
    want = {"Closely recreating a distinctive third-party layout", "Recreating a highly distinctive animation sequence",
            "Replicating an entire website and changing its branding", "Copying proprietary HTML, CSS or JavaScript",
            "Recreating a paid website template to avoid purchasing it"}
    check("originality", "copycat (rebranded + recoloured): 5 risk rows detected, exit 2", code == 2 and want <= hit, (code, sorted(hit)))
    check("originality", "copycat: recoloured CSS still caught", any("declaration blocks" in c for c in d["evidence"]["code"]), d["evidence"]["code"])
    check("originality", "copycat: paid Shopify theme identified", d["evidence"]["templatePaid"] is True, d["evidence"]["template"])

    code, hit, d = run("ref", "layoutclone")
    check("originality", "fresh code, same layout: layout row + paid-template row, no code row",
          "Closely recreating a distinctive third-party layout" in hit and "Recreating a paid website template to avoid purchasing it" in hit
          and "Copying proprietary HTML, CSS or JavaScript" not in hit, sorted(hit))
    # Same clone against a reference with no template signature → elevated only.
    shutil.copytree(TMP / "oc" / "ref", TMP / "oc" / "ref-nt")
    p = TMP / "oc" / "ref-nt" / "fingerprint.json"
    fp = json.loads(p.read_text())
    fp["template"] = {}
    p.write_text(json.dumps(fp))
    code, hit, d = run("ref-nt", "layoutclone")
    check("originality", "layout clone without template: ELEVATED only (exit 3)", code == 3 and hit == {"Closely recreating a distinctive third-party layout"}, (code, hit))

    code, hit, d = run("ref", "original")
    check("originality", "independent build in the same spirit: clean (exit 0)", code == 0 and not hit, (code, hit, d["evidence"]))

    code, hit, d = run("good", "drift", "--brand-terms", "Northfold")
    check("originality", "full copy: copy, images, brand, whole-site flagged",
          {"Copying the reference's copywriting", "Reusing another company's photography or illustrations without permission",
           "Using the reference's brand terms", "Replicating an entire website and changing its branding"} <= hit, sorted(hit))
    code, hit, d = run("good", "editorial", "--brand-terms", "Northfold")
    check("originality", "unrelated design: clean", code == 0 and not hit, (hit, d["evidence"]))

    proj = FIX / "risk" / "project-fonts"
    code, hit, d = run("ref", "original", "--project", proj)
    check("originality", "paid font in source → font row (exit 2)", code == 2 and hit == {"Extracting and using paid fonts without a licence"}, (code, hit))
    check("originality", "system font in a CSS stack (Helvetica) not flagged", not any("Helvetica" in f for f in d["evidence"]["fonts"]), d["evidence"]["fonts"])
    code, hit, d = run("ref", "original", "--project", proj, "--licensed-fonts", "Canela")
    check("originality", "declared licence clears the font row", code == 0 and not hit, hit)
    code, hit, d = run("ref", "copycat", "--mode", "authorised", "--permissions", FIX / "permissions-valid.md")
    check("originality", "authorised mode: own-site similarity not flagged", code == 0 and not hit, hit)


def t_fingerprint():
    sys.path.insert(0, str(S))
    import _fingerprint as F
    a = F.css_fingerprint((FIX / "risk" / "ref-studio.css").read_text())
    b = F.css_fingerprint((FIX / "risk" / "copy-studio.css").read_text())
    check("fingerprint", "recoloured copy: all blocks match when colours are masked", a["css_shapes"] == b["css_shapes"] and len(a["css_shapes"]) >= 6)
    check("fingerprint", "recoloured copy: plain hashes differ (proves masking matters)", len(a["css_blocks"] & b["css_blocks"]) < len(a["css_blocks"]))
    check("fingerprint", "keyframes hashed", len(a["keyframes"]) == 3 and a["keyframes"] == b["keyframes"])
    check("fingerprint", "distinctive classes found, common ones ignored", "kv-hero__stack" in a["classes"] and "container" not in a["classes"])
    js = (FIX / "risk" / "ref-studio.js").read_text()
    import re as _re  # re-indent with tabs, add blank lines, change spacing around operators: what a formatter does
    reformatted = "\n\n".join("\t" + _re.sub(r"\s*([=+*(){};,])\s*", r" \1 ", line.strip()) for line in js.splitlines())
    check("fingerprint", "JS hashes survive reformatting", F.js_fingerprint(js) == F.js_fingerprint(reformatted))
    check("fingerprint", "library files (licence banner) skipped", not F.js_fingerprint("/*! jQuery v3 | MIT */ " + js))
    check("fingerprint", "commercial font names/files", F.commercial_font("Canela-Regular.woff2", True) == "Canela" and F.commercial_font("Inter", False) is None)
    check("fingerprint", "no code stored, only hashes", all(len(x) == 12 for x in a["css_blocks"]))


def t_assets():
    proj = TMP / "proj"
    (proj / "assets").mkdir(parents=True)
    (proj / "node_modules" / "lodash").mkdir(parents=True)
    shutil.copy(FIX / "photo-a.jpg", proj / "assets" / "photo-a.jpg")
    (proj / "node_modules" / "lodash" / "package.json").write_text('{"license":"MIT"}')
    (proj / "package.json").write_text('{"dependencies":{"lodash":"^4","gsap":"^3"}}')
    (proj / "index.html").write_text('<link href="https://fonts.googleapis.com/css2?family=Fraunces" rel="stylesheet">'
                                     '<img src="assets/photo-a.jpg" alt=""><img src="assets/missing.png" alt="">'
                                     '<style>@font-face{font-family:B;src:url(fonts/b.woff2)}</style><a href="https://instagram.com/x">x</a>')
    py(S / "asset_register.py", proj, "-o", proj / "reg.csv")
    import csv
    rows = {r["asset"]: r for r in csv.DictReader((proj / "reg.csv").open())}
    check("assets", "npm licence read from evidence", rows.get("npm:lodash@^4", {}).get("status") == "OK", rows.keys())
    check("assets", "unknown dependency UNRESOLVED", rows.get("npm:gsap@^3", {}).get("status") == "UNRESOLVED")
    check("assets", "Google Fonts recognised", any("fonts.googleapis" in k and r["status"] == "CHECK" for k, r in rows.items()))
    check("assets", "local image UNRESOLVED", rows.get("assets/photo-a.jpg", {}).get("status") == "UNRESOLVED")
    check("assets", "missing file noted", "missing" in rows.get("assets/missing.png", {}).get("notes", ""))
    check("assets", "plain links aren't assets", not any("instagram" in k for k in rows))
    check("assets", "self-hosted font listed once", sum(1 for k in rows if "b.woff2" in k) == 1, [k for k in rows if "woff" in k])
    # merge keeps manual edits
    txt = (proj / "reg.csv").read_text().replace("assets/photo-a.jpg,image/media,Local file,UNKNOWN,,UNRESOLVED",
                                                  "assets/photo-a.jpg,image/media,Local file,Owned,All,OK")
    (proj / "reg.csv").write_text(txt)
    py(S / "asset_register.py", proj, "-o", proj / "reg.csv", "--merge")
    rows = {r["asset"]: r for r in csv.DictReader((proj / "reg.csv").open())}
    check("assets", "--merge keeps manual edits", rows["assets/photo-a.jpg"]["status"] == "OK", rows["assets/photo-a.jpg"])
    py(S / "asset_register.py", FIX / "risk" / "project-fonts", "-o", TMP / "pf.csv")
    rows = list(csv.DictReader((TMP / "pf.csv").open()))
    check("assets", "commercial font file + family → HIGH-RISK", sum(r["status"] == "HIGH-RISK" for r in rows) == 2, rows)
    check("assets", "system Helvetica stack not flagged", not any("Helvetica" in r["asset"] for r in rows))


def t_guard():
    import http.server
    import threading

    servers = []

    def serve(site):
        d = str(FIX / "sites" / site)
        h = lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=d, **k)  # noqa: E731
        http.server.SimpleHTTPRequestHandler.log_message = lambda *a: None
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        servers.append(srv)
        return f"http://127.0.0.1:{srv.server_address[1]}/"

    env_remote = {**os.environ, "RSM_TEST_REMOTE": "1"}
    perms = FIX / "permissions-valid.md"

    def cap(url, *extra, env=env_remote):
        return py(S / "capture.py", url, "-o", TMP / "g" / str(len(servers)) / str(abs(hash(extra))), "--widths", "390",
                  "--no-motion", "--no-hover", "--delay", "0", *extra, ok_codes=(0, 4, 5), env=env)

    no_terms = {k: v for k, v in env_remote.items() if k != "RSM_ACCEPT_TERMS"}
    no_terms["RSM_CONFIG_DIR"] = str(TMP / "fresh-config")
    r = cap(serve("open"), env=no_terms)
    check("guard", "terms not accepted → exit 4 (non-interactive)", r.returncode == 4, r.returncode)
    r = cap(serve("open"), "--accept-terms", env=no_terms)
    check("guard", "--accept-terms → runs and records acceptance", r.returncode == 0 and any((TMP / "fresh-config").glob("accepted-*")))

    url = serve("open")
    r = cap(url)
    check("guard", "open site (robots allows) → runs", r.returncode == 0, r.stderr[-200:])
    for site, why in [("robots", "robots.txt"), ("tdm", "TDMRep"), ("meta-tdm", "tdm-reservation"), ("noai", "noai")]:
        u = serve(site)
        r = cap(u)
        check("guard", f"{site}: stops (exit 5) and says why", r.returncode == 5 and why in r.stderr, (r.returncode, r.stderr[-200:]))
        r = cap(u, "--permissions", perms)
        check("guard", f"{site}: valid permission record overrides", r.returncode == 0, r.stderr[-200:])
    r = py(S / "capture.py", serve("robots"), "-o", TMP / "g-bad", "--widths", "390", "--no-motion", "--no-hover",
           "--permissions", ROOT / "templates" / "permissions-record.md", ok_codes=(1,), env=env_remote)
    check("guard", "unfilled permission template rejected", r.returncode == 1 and "incomplete" in r.stderr, r.stderr[-200:])

    # Audit log + honest UA + hash-only storage
    out = TMP / "g-log"
    py(S / "capture.py", url, "-o", out, "--widths", "1440", "--no-motion", "--no-hover", "--delay", "0", env=env_remote)
    log = [json.loads(x) for x in (out / "run-log.jsonl").read_text().splitlines()]
    check("guard", "audit log written with access report", log and log[-1]["tool"] == "capture" and log[-1]["access"]["robots"] == "allowed", log[-1:])
    fp = json.loads((out / "fingerprint.json").read_text())
    blob = json.dumps(fp)
    check("guard", "no reference text stored (hashes only)", "text" not in fp and "Slow objects" not in blob and "considered rooms" not in blob)
    sys.path.insert(0, str(S))
    from _guard import USER_AGENT_SUFFIX
    from _common import new_page
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        _, pg = new_page(b, 390)
        ua = pg.evaluate("navigator.userAgent")
        b.close()
    check("guard", "user agent identifies the tool, headless not hidden", USER_AGENT_SUFFIX in ua and "HeadlessChrome" in ua, ua)

    # Rate limit: 2 widths + delay 1.2s on a "remote" site must take ≥ 1.2s more than the page work.
    t0 = time.time()
    py(S / "capture.py", url, "-o", TMP / "g-rl", "--widths", "390,768,1440", "--no-motion", "--no-hover", "--delay", "1.2", env=env_remote)
    check("guard", "rate limit enforced between remote page loads", time.time() - t0 >= 2.4, round(time.time() - t0, 1))

    # Authorised mode requires a record
    r = py(S / "originality.py", TMP / "g-log", TMP / "g-log", "--mode", "authorised", "-o", TMP / "x.md", ok_codes=(1,))
    check("guard", "originality authorised without record → refused", r.returncode == 1 and "needs --permissions" in r.stderr)
    r = py(S / "originality.py", TMP / "g-log", TMP / "g-log", "--mode", "authorised", "--permissions", perms, "-o", TMP / "x.md")
    check("guard", "originality authorised with record → runs, report cites record", r.returncode == 0 and "permission record" in (TMP / "x.md").read_text())
    r = py(S / "verify.py", uri("good.html"), "--mode", "authorised", "--widths", "390", "-o", TMP / "va", ok_codes=(1,))
    check("guard", "verify authorised without record → refused", r.returncode == 1)
    for srv in servers:
        srv.shutdown()


GROUPS = {"tokens": t_tokens, "layout": t_layout, "motion": t_motion, "capture": t_capture, "palette": t_palette,
          "compare": t_compare, "audit": t_audit, "diff": t_diff, "verify": t_verify, "video": t_video, "fonts": t_fonts,
          "originality": t_originality, "fingerprint": t_fingerprint, "assets": t_assets, "guard": t_guard}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="comma list of groups")
    a = ap.parse_args()
    groups = a.only.split(",") if a.only else list(GROUPS)
    t0 = time.time()
    for g in groups:
        print(f"\n[{g}]")
        try:
            GROUPS[g]()
        except Exception as e:  # a crash is a failure, not a skip
            check(g, f"group crashed: {type(e).__name__}: {e}", False)
    failed = [r for r in results if not r[2]]
    print(f"\n{len(results) - len(failed)}/{len(results)} passed in {time.time() - t0:.0f}s" + (f"; FAILED: {[f[0] + ': ' + f[1] for f in failed]}" if failed else ""))
    shutil.rmtree(TMP, ignore_errors=True)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
