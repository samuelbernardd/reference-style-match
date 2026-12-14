#!/usr/bin/env python3
"""verify.py: render a build, audit it, compare it, rank what to fix, and track progress.

    # Original Design mode: compare against YOUR approved design, plus style-level vs the reference
    python3 verify.py http://localhost:3000 --target-dir approved/ --reference-dir captures/ref -o verify/
    # Authorised Recreation mode: pixel-level against the original you're authorised to recreate
    python3 verify.py http://localhost:3000 --mode authorised --target-dir captures/original -o verify/
    # No target yet: audit + responsive + keyboard only
    python3 verify.py http://localhost:3000 -o verify/

Each run creates verify/iteration-N/ with screenshots, audits, diffs and report.md, and appends
to verify/history.json. Run it again after each round of fixes: it reports what improved and
whether progress has PLATEAUED (two rounds in a row under 3% better) or the ACCEPTANCE criteria
are met. Then stop.

Target screenshots: files named <width>-full.png (or <width>.png) in --target-dir, which is
exactly what capture.py writes. For an approved design exported from Figma or similar, name
the exports the same way (e.g. 390-full.png, 1440-full.png).

Every check that ran is listed in the report under 'ran'; anything skipped is listed with a
reason. Nothing is scored that wasn't measured.
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import SCRIPTS, WIDTHS, js, launch, new_page, settle, write_json  # noqa: E402
import _guard as G  # noqa: E402

SEV = {"critical": 100, "high": 60, "medium": 30, "low": 10}

def keyboard_walk(page, max_tabs=40):
    """Tab through the page with a real keyboard. Records the order, whether each stop has a
    visible focus indicator, and focus traps. All OBSERVED."""
    stops, seen = [], []
    page.keyboard.press("Escape")
    page.evaluate("() => { document.activeElement && document.activeElement.blur(); window.scrollTo(0, 0); }")
    for i in range(max_tabs):
        page.keyboard.press("Tab")
        page.wait_for_timeout(60)
        info = page.evaluate("""() => {
          const e = document.activeElement; if (!e || e === document.body) return null;
          const r = e.getBoundingClientRect();
          const id = e.tagName.toLowerCase() + (e.id ? '#' + e.id : '') + ':' + (e.textContent || e.getAttribute('aria-label') || '').trim().slice(0, 24);
          return { id, y: Math.round(r.top + scrollY), x: Math.round(r.left), w: Math.round(r.width), h: Math.round(r.height),
                   vx: r.left, vy: r.top, onScreen: r.bottom > 0 && r.top < innerHeight && r.width > 0 && r.height > 0 };
        }""")
        if info and info["onScreen"]:
            # Visible indicator = the page looks different with the element focused vs unfocused.
            # Whole-viewport screenshots with animations frozen: immune to zoomed mobile layouts
            # (no viewport meta) and to unrelated looping animations.
            try:
                import cv2
                import numpy as np
                focused = page.screenshot(animations="disabled")
                page.evaluate("() => document.activeElement && document.activeElement.blur()")  # Tab continues from here
                blurred = page.screenshot(animations="disabled")
                fa = cv2.imdecode(np.frombuffer(focused, np.uint8), cv2.IMREAD_COLOR)
                fb = cv2.imdecode(np.frombuffer(blurred, np.uint8), cv2.IMREAD_COLOR)
                n_changed = int((cv2.absdiff(fa, fb).max(axis=2) > 40).sum())
                scale = page.evaluate("visualViewport ? visualViewport.scale : 1")
                need = max(12, 0.5 * (info["w"] + info["h"]) * scale)  # roughly a ring along half the perimeter
                info["visibleIndicator"] = n_changed >= need
                info["indicatorPixels"] = n_changed
            except Exception:
                info["visibleIndicator"] = None
        elif info:
            info["visibleIndicator"] = None
        if not info:
            continue
        if info["id"] in seen and len(seen) > 2 and info["id"] == seen[0]:
            break  # wrapped around to the start
        seen.append(info["id"])
        stops.append(info)
    issues = []
    no_ring = [s for s in stops if s["visibleIndicator"] is False]
    if no_ring:
        issues.append({"id": "focus-not-visible", "severity": "high", "category": "accessibility", "wcag": "2.4.7",
                       "message": f"{len(no_ring)} of {len(stops)} focus stops show no visible focus indicator",
                       "target": ", ".join(s["id"] for s in no_ring[:4])})
    offscreen = [s for s in stops if not s["onScreen"]]
    if offscreen:
        issues.append({"id": "focus-offscreen", "severity": "medium", "category": "accessibility", "wcag": "2.4.11",
                       "message": f"{len(offscreen)} focus stops are off-screen or hidden when focused",
                       "target": ", ".join(s["id"] for s in offscreen[:4])})
    back = sum(1 for a, b in zip(stops, stops[1:]) if b["y"] < a["y"] - 200)
    if back > 1:
        issues.append({"id": "focus-order", "severity": "medium", "category": "accessibility", "wcag": "2.4.3",
                       "message": f"Focus jumps back up the page {back} times (check tab order)", "target": "page"})
    if len(stops) >= 3 and len(set(s["id"] for s in stops[-6:])) <= 2 and len(stops) == max_tabs:
        issues.append({"id": "focus-trap", "severity": "critical", "category": "accessibility", "wcag": "2.1.2",
                       "message": "Focus seems stuck cycling through the same elements", "target": stops[-1]["id"]})
    return {"stops": len(stops), "order": [s["id"] for s in stops[:25]], "issues": issues, "provenance": "observed (real Tab key presses; indicator = focused vs unfocused screenshots differ)"}


def find_axe(explicit):
    cands = [explicit] if explicit else []
    cands += [pathlib.Path.cwd() / "node_modules/axe-core/axe.min.js", SCRIPTS.parent / "node_modules/axe-core/axe.min.js"]
    for c in cands:
        if c and pathlib.Path(c).is_file():
            return pathlib.Path(c)
    return None


def run_axe(page, axe_path):
    page.add_script_tag(path=str(axe_path))
    res = page.evaluate("""async () => { const r = await axe.run(document, { runOnly: ['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa'] });
      return r.violations.map(v => ({ id: 'axe:' + v.id, impact: v.impact, help: v.help, nodes: v.nodes.length,
        target: v.nodes.slice(0,3).map(n => n.target.join(' ')).join(', ') })) }""")
    m = {"critical": "critical", "serious": "high", "moderate": "medium", "minor": "low"}
    return [{"id": v["id"], "severity": m.get(v["impact"], "medium"), "category": "accessibility",
             "message": f'{v["help"]} ({v["nodes"]} elements)', "target": v["target"]} for v in res]


def target_for(target_dir, w):
    if not target_dir:
        return None
    for name in (f"{w}-full.png", f"{w}.png"):
        p = pathlib.Path(target_dir) / "screens" / name
        q = pathlib.Path(target_dir) / name
        for c in (p, q):
            if c.is_file():
                return c
    return None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("url")
    ap.add_argument("-o", "--out", default="verify")
    ap.add_argument("--mode", choices=["original", "authorised"], default="original")
    ap.add_argument("--target-dir", help="approved design (original) or authorised original (authorised) screenshots")
    ap.add_argument("--reference-dir", help="capture.py output of a third-party reference (style-level comparison only)")
    ap.add_argument("--widths", default=",".join(map(str, WIDTHS)))
    ap.add_argument("--browsers", default="chromium", help="e.g. chromium,firefox,webkit (cross-browser if installed)")
    ap.add_argument("--axe", help="path to axe.min.js (auto-detected from node_modules/axe-core)")
    ap.add_argument("--accept-ssim", type=float, default=0.97, help="acceptance: min SSIM vs target at every width")
    ap.add_argument("--accept-max-high", type=int, default=0, help="acceptance: max critical+high issues")
    G.add_args(ap)
    a = ap.parse_args()
    G.accept_terms(a.accept_terms)
    perms = G.load_permissions(a.permissions) if (a.mode == "authorised" or a.permissions) else None
    limiter = G.RateLimiter(a.delay)

    root = pathlib.Path(a.out)
    root.mkdir(parents=True, exist_ok=True)
    hist_path = root / "history.json"
    history = json.loads(hist_path.read_text()) if hist_path.exists() else []
    it = len(history) + 1
    out = root / f"iteration-{it}"
    (out / "screens").mkdir(parents=True, exist_ok=True)
    widths = [int(w) for w in a.widths.split(",")]
    browsers = [b.strip() for b in a.browsers.split(",") if b.strip()]
    ran, skipped, findings, per_width = [], [], [], {}
    access = None
    axe = find_axe(a.axe)
    if not axe:
        skipped.append("axe-core: not installed (npm i axe-core): built-in accessibility heuristics only")
    if a.mode == "original" and a.target_dir:
        ran.append("pixel comparison against the APPROVED design (Original Design mode)")
    if a.mode == "authorised" and not a.target_dir:
        skipped.append("pixel comparison: authorised mode needs --target-dir")

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        for bname in browsers:
            try:
                browser = launch(p, bname)
            except Exception as e:
                skipped.append(f"{bname}: not available ({str(e).splitlines()[0][:80]}). Run: playwright install {bname}")
                continue
            if bname == browsers[0]:
                c0, _ = new_page(browser, 1440)
                access = G.access_check(c0.request, a.url, perms)
                c0.close()
            bw = widths if bname == browsers[0] else [w for w in widths if w in (390, 1440)] or widths[:1]
            for w in bw:
                ctx, page = new_page(browser, w)
                try:
                    limiter.wait(a.url)
                    page.goto(a.url, wait_until="load", timeout=45000)
                except Exception as e:
                    skipped.append(f"{bname}@{w}: page failed to load ({str(e)[:80]})")
                    ctx.close()
                    continue
                settle(page)
                tag = f"{w}" if bname == browsers[0] else f"{bname}-{w}"
                shot = out / "screens" / f"{tag}-full.png"
                page.screenshot(path=shot, full_page=True)
                page.screenshot(path=out / "screens" / f"{tag}.png")
                audit = page.evaluate(js("audit.js"))
                write_json(out / f"audit-{tag}.json", audit)
                ran.append(f"audit @{tag}")
                for i in audit["issues"]:
                    findings.append({**i, "where": tag, "priority": SEV[i["severity"]]})
                entry = {"issues": audit["counts"], "metrics": audit["metrics"]}
                if bname == browsers[0] and w in (390, 1440):
                    kb = keyboard_walk(page)
                    write_json(out / f"keyboard-{w}.json", kb)
                    ran.append(f"keyboard walk @{w} ({kb['stops']} stops)")
                    for i in kb["issues"]:
                        findings.append({**i, "where": tag, "priority": SEV[i["severity"]]})
                    if axe:
                        try:
                            for i in run_axe(page, axe):
                                findings.append({**i, "where": tag, "priority": SEV[i["severity"]]})
                            ran.append(f"axe-core @{w}")
                        except Exception as e:
                            skipped.append(f"axe-core @{w}: {str(e)[:80]}")
                # Pixel comparison vs target (approved design or authorised original)
                tgt = target_for(a.target_dir, w) if bname == browsers[0] else None
                if tgt:
                    d = out / f"diff-{w}"
                    subprocess.run([sys.executable, str(SCRIPTS / "visual_diff.py"), str(tgt), str(shot), "-o", str(d),
                                    "--fold", str(page.viewport_size["height"]), "--json"], capture_output=True, text=True, check=False)
                    if (d / "diff.json").exists():
                        dj = json.loads((d / "diff.json").read_text())
                        entry["ssim"] = dj["ssim"]
                        entry["changedPixels"] = dj["changedPixelsAligned"]
                        ran.append(f"visual diff vs target @{w}")
                        for r in dj["regions"]:
                            findings.append({"id": f"diff-{r['category']}", "severity": "high" if r["impact"] > 20 else "medium" if r["impact"] > 3 else "low",
                                             "category": "visual", "message": r.get("note") or f"{r['category']} differs in box {r['box']}",
                                             "target": f"see {d.name}/regions.png", "where": tag, "priority": round(min(95, r["impact"] * 1.2), 1)})
                elif a.target_dir and bname == browsers[0]:
                    skipped.append(f"visual diff @{w}: no target screenshot for this width")
                # Style-level comparison vs third-party reference
                if a.reference_dir and bname == browsers[0]:
                    ref = pathlib.Path(a.reference_dir) / "screens" / f"{w}.png"
                    if ref.exists():
                        r = subprocess.run([sys.executable, str(SCRIPTS / "compare.py"), str(ref), str(out / "screens" / f"{tag}.png"),
                                            "-o", str(out / f"style-{w}.png")], capture_output=True, text=True, check=False)
                        entry["styleCompare"] = [ln.strip() for ln in r.stdout.splitlines() if "OFF" in ln or "missing" in ln]
                        ran.append(f"style compare vs reference @{w}")
                        for ln in entry["styleCompare"]:
                            findings.append({"id": "style-drift", "severity": "medium", "category": "visual", "message": f"vs reference: {ln}",
                                             "target": f"style-{w}.png", "where": tag, "priority": 30})
                if bname != browsers[0]:
                    base = out / "screens" / f"{w}-full.png"
                    if base.exists():
                        d = out / f"xbrowser-{tag}"
                        subprocess.run([sys.executable, str(SCRIPTS / "visual_diff.py"), str(base), str(shot), "-o", str(d), "--json"],
                                       capture_output=True, text=True, check=False)
                        if (d / "diff.json").exists():
                            dj = json.loads((d / "diff.json").read_text())
                            entry["vsChromiumSSIM"] = dj["ssim"]
                            ran.append(f"cross-browser {bname} vs {browsers[0]} @{w}")
                            if dj["ssim"] < 0.95:
                                findings.append({"id": "cross-browser-difference", "severity": "medium", "category": "visual",
                                                 "message": f"{bname} renders noticeably differently (SSIM {dj['ssim']})", "target": f"{d.name}/regions.png",
                                                 "where": tag, "priority": 35})
                per_width[tag] = entry
                ctx.close()
            browser.close()

    # De-duplicate the same issue across widths, keep the worst, list where it occurs.
    merged = {}
    for f in findings:
        k = (f["id"], f.get("target", "")[:60], f["message"][:60] if f["category"] == "visual" else "")
        if k not in merged:
            merged[k] = {**f, "where": [f["where"]]}
        else:
            merged[k]["where"].append(f["where"])
            merged[k]["priority"] = max(merged[k]["priority"], f["priority"])
    ranked = sorted(merged.values(), key=lambda f: (-f["priority"], -len(f["where"])))

    ssims = [v["ssim"] for v in per_width.values() if "ssim" in v]
    counts = {s: sum(1 for f in ranked if f["severity"] == s) for s in SEV}
    score = round(sum(f["priority"] for f in ranked) + (sum(1 - s for s in ssims) / len(ssims) * 1000 if ssims else 0), 1)
    accepted = (counts["critical"] + counts["high"] <= a.accept_max_high) and (not ssims or min(ssims) >= a.accept_ssim)
    record = {"iteration": it, "time": datetime.datetime.now().isoformat(timespec="seconds"), "url": a.url, "mode": a.mode,
              "score": score, "minSSIM": min(ssims) if ssims else None, "counts": counts}
    history.append(record)
    hist_path.write_text(json.dumps(history, indent=2))

    status = "ACCEPTED: criteria met" if accepted else "keep going"
    if len(history) >= 3 and not accepted:
        s1, s2, s3 = (h["score"] for h in history[-3:])
        if s1 > 0 and (s1 - s2) / s1 < 0.03 and (s2 - s3) / max(s2, 1e-6) < 0.03:
            status = "PLATEAU: under 3% improvement two rounds running. Stop and report what's left."
    trend = ""
    if len(history) >= 2:
        prev = history[-2]["score"]
        trend = (f"better than last round ({prev} → {score})" if score < prev else f"worse than last round ({prev} → {score})" if score > prev else f"no change from last round ({score})")

    report = {"iteration": it, "status": status, "trend": trend, "mode": a.mode, "score": score, "counts": counts,
              "perWidth": per_width, "ranked": ranked[:60], "ran": ran, "skipped": skipped,
              "note": "score = sum of issue priorities + (1-SSIM)×1000 averaged; lower is better. Not an accuracy percentage."}
    write_json(out / "report.json", report)
    G.log_run(root, "verify", url=a.url, iteration=it, mode=a.mode, permission=perms, status=status,
              access=access)
    md = [f"# Verify: iteration {it}", "", f"**{status}**  {trend}", "", f"Mode: {a.mode}  ·  score {score} (lower is better)  ·  "
          + "  ".join(f"{k} {v}" for k, v in counts.items()), ""]
    if per_width:
        md += ["| width | issues | SSIM vs target | transfer | LCP | CLS |", "|---|---|---|---|---|---|"]
        for t, e in per_width.items():
            m = e["metrics"]
            md.append(f"| {t} | {e['issues'] or '-'} | {e.get('ssim', '-')} | {m['transferKB']} KB | {(m['lcp'] or {}).get('ms', '-')} | {m['cls']} |")
    md += ["", "## Fix in this order", ""]
    for n, f in enumerate(ranked[:25], 1):
        md.append(f"{n}. **[{f['severity']}] {f['category']}**: {f['message']}  \n   `{f.get('target', '')[:90]}` at {', '.join(f['where'][:6])}"
                  + (f"  (WCAG {f['wcag']})" if f.get("wcag") else ""))
    md += ["", "## Ran", ""] + [f"- {r}" for r in ran] + ["", "## Skipped", ""] + ([f"- {s}" for s in skipped] or ["- nothing"])
    (out / "report.md").write_text("\n".join(md) + "\n")
    print("\n".join(md[:14 + min(10, len(ranked))]))
    print(f"\nFull report: {out}/report.md")


if __name__ == "__main__":
    main()
