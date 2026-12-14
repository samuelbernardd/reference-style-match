#!/usr/bin/env python3
"""visual_diff.py: region-level comparison of a build against a target screenshot.

    python3 visual_diff.py target.png build.png -o diff/            # same viewport width
    python3 visual_diff.py target.png build.png -o diff/ --json

"Target" means YOUR approved design (Original Design mode) or a page you're authorised to
recreate (Authorised Recreation mode). Don't use it to chase pixel-match with a third-party
site you're only referencing: use compare.py for style-level matching there.

Outputs:
  heatmap.png   where the images differ (brighter = bigger difference)
  overlay.png   50/50 blend: ghosting shows misalignment
  regions.png   the build, with ranked discrepancy boxes drawn and numbered
  diff.json     metrics + ranked regions

Metrics (all MEASURED):
  ssim              structural similarity, 0-1 (1 = identical); computed on greyscale at 50% scale
  changedPixels     share of pixels differing by more than the noise threshold
  shifts            rows where build content starts sitting higher/lower than the target (root causes)
  changedPixels     raw, and after compensating those shifts (what's left is a real difference)
Each region gets: bounding box, area, mean difference, above-the-fold flag, a likely category
(layout/spacing, typography, colour, imagery) from edge-vs-colour analysis, and an impact
score (area × intensity × fold weight). Categories are INFERRED hints to guide the fix.
"""
import argparse
import json
import pathlib

import cv2
import numpy as np


def load_pair(a_path, b_path):
    a = cv2.imread(str(a_path), cv2.IMREAD_COLOR)
    b = cv2.imread(str(b_path), cv2.IMREAD_COLOR)
    if a is None or b is None:
        raise SystemExit("Could not read one of the images.")
    if a.shape[1] != b.shape[1]:
        b = cv2.resize(b, (a.shape[1], round(b.shape[0] * a.shape[1] / b.shape[1])), interpolation=cv2.INTER_AREA)
    h = max(a.shape[0], b.shape[0])
    pad = lambda im: cv2.copyMakeBorder(im, 0, h - im.shape[0], 0, 0, cv2.BORDER_CONSTANT, value=(255, 0, 255))  # noqa: E731
    return pad(a), pad(b), (a.shape[0], b.shape[0])


def ssim(a, b):
    a = a.astype(np.float32)
    b = b.astype(np.float32)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    mu_a, mu_b = cv2.GaussianBlur(a, (11, 11), 1.5), cv2.GaussianBlur(b, (11, 11), 1.5)
    sa = cv2.GaussianBlur(a * a, (11, 11), 1.5) - mu_a ** 2
    sb = cv2.GaussianBlur(b * b, (11, 11), 1.5) - mu_b ** 2
    sab = cv2.GaussianBlur(a * b, (11, 11), 1.5) - mu_a * mu_b
    m = ((2 * mu_a * mu_b + c1) * (2 * sab + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (sa + sb + c2))
    return float(m.mean()), m


def align_rows(ga, gb, max_shift=300, block=16, penalty=20.0):
    """Piecewise vertical alignment of build rows to target rows.

    Content often shifts when something above it changes height. Comparing row-to-row then
    marks everything below as different and buries the real cause. This finds, for each target
    row, the build offset that best matches it (a small set of shifts, changed only where the
    content actually moves), using dynamic programming over per-row differences.
    Returns (shift_per_row, transitions[(y, from_shift, to_shift)]).
    """
    n = ga.shape[0]
    A = ga.astype(np.float32)
    B = gb.astype(np.float32)
    # Candidate shifts: best local shift per block of rows, plus 0.
    cands = {0: 1}
    for y0 in range(0, n - block, block):
        best, bs = 1e9, 0
        for sft in range(-max_shift, max_shift + 1):
            y1 = y0 + sft
            if y1 < 0 or y1 + block > B.shape[0]:
                continue
            d = float(np.abs(A[y0:y0 + block] - B[y1:y1 + block]).mean())
            if d < best - 1e-6:
                best, bs = d, sft
        flat = float(A[y0:y0 + block].std()) < 2.0  # blank rows match any shift: no evidence
        if best < 3.0 and not flat:
            cands[bs] = cands.get(bs, 0) + 1
    S = sorted(sorted(cands, key=lambda k: -cands[k])[:12])
    INF = 1e9
    cost = np.full((n, len(S)), INF, np.float32)
    for j, sft in enumerate(S):
        ys = np.arange(n)
        ok = (ys + sft >= 0) & (ys + sft < B.shape[0])
        cost[ok, j] = np.abs(A[ys[ok]] - B[ys[ok] + sft]).mean(axis=1)
    # Viterbi: minimise row costs + a penalty per shift change.
    dp = cost[0].copy()
    back = np.zeros((n, len(S)), np.int32)
    for y in range(1, n):
        trans = dp[None, :] + penalty * (1 - np.eye(len(S)))
        back[y] = trans.argmin(axis=1)
        dp = trans.min(axis=1) + cost[y]
    path = np.zeros(n, np.int32)
    path[-1] = int(dp.argmin())
    for y in range(n - 1, 0, -1):
        path[y - 1] = back[y, path[y]]
    shifts = np.array([S[j] for j in path])
    raw = [(int(y), int(shifts[y - 1]), int(shifts[y])) for y in range(1, n) if shifts[y] != shifts[y - 1]]
    # Merge transitions that sit close together (a changed element whose rows match nothing well)
    # into one net change.
    transitions = []
    for y, f, t in raw:
        if transitions and y - transitions[-1][0] < 30:
            transitions[-1] = (transitions[-1][0], transitions[-1][1], t)
        else:
            transitions.append((y, f, t))
    transitions = [tr for tr in transitions if tr[1] != tr[2]]
    return shifts, transitions


def categorise(a, b, box):
    x, y, w, h = box
    ra, rb = a[y:y + h, x:x + w], b[y:y + h, x:x + w]
    ga, gb = cv2.cvtColor(ra, cv2.COLOR_BGR2GRAY), cv2.cvtColor(rb, cv2.COLOR_BGR2GRAY)
    ea, eb = cv2.Canny(ga, 60, 160), cv2.Canny(gb, 60, 160)
    hsv_a, hsv_b = cv2.cvtColor(ra, cv2.COLOR_BGR2HSV), cv2.cvtColor(rb, cv2.COLOR_BGR2HSV)
    hue_shift = float(np.abs(hsv_a[..., 0].astype(int) - hsv_b[..., 0].astype(int)).mean())
    lum_shift = float(np.abs(ga.astype(int) - gb.astype(int)).mean())
    edge_density = float(((ea > 0) | (eb > 0)).mean())
    texture = float(cv2.Laplacian(ga, cv2.CV_64F).var())
    # Colour change: the shapes stay put (edges within 2px of each other), the pixels change.
    k = np.ones((5, 5), np.uint8)
    ea_d, eb_d = cv2.dilate(ea, k), cv2.dilate(eb, k)
    unmatched = ((eb > 0) & (ea_d == 0)).sum() + ((ea > 0) & (eb_d == 0)).sum()
    moved = unmatched / max(1, ((ea > 0) | (eb > 0)).sum())
    if (hue_shift > 6 or lum_shift > 12) and moved < 0.45:
        return "colour"
    if texture > 1500 and edge_density > 0.15:
        return "imagery"
    if edge_density > 0.06 and h < 220:
        return "typography"
    return "layout/spacing"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("build")
    ap.add_argument("-o", "--out", default="diff")
    ap.add_argument("--fold", type=int, default=900, help="viewport height in target pixels (above-the-fold weighting)")
    ap.add_argument("--noise", type=int, default=24, help="per-pixel difference treated as noise (0-255)")
    ap.add_argument("--max-regions", type=int, default=12)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    A, B, (ha, hb) = load_pair(a.target, a.build)
    ga, gb = cv2.cvtColor(A, cv2.COLOR_BGR2GRAY), cv2.cvtColor(B, cv2.COLOR_BGR2GRAY)
    half = lambda g: cv2.resize(g, (g.shape[1] // 2, g.shape[0] // 2), interpolation=cv2.INTER_AREA)  # noqa: E731
    s, smap = ssim(half(ga), half(gb))
    raw_changed = float((cv2.GaussianBlur(cv2.absdiff(A, B).max(axis=2), (5, 5), 0) > a.noise).mean())

    # Only compare the target's real height; extra build height is reported, not diffed.
    A, B = A[:ha], B[:max(ha, hb)]
    ga, gb = ga[:ha], gb[:max(ha, hb)]
    hs, transitions = align_rows(half(ga), half(gb))
    shift = np.repeat(hs * 2, 2)[:ha]
    if len(shift) < ha:
        shift = np.pad(shift, (0, ha - len(shift)), mode="edge")
    # Refine each constant-shift segment at full resolution (±2px): the search ran at half scale.
    gA, gB = ga.astype(np.float32), gb.astype(np.float32)
    seg_start = 0
    for y in range(1, ha + 1):
        if y == ha or shift[y] != shift[seg_start]:
            ys = np.arange(seg_start, y)
            best, bs = None, shift[seg_start]
            for d in (-2, -1, 0, 1, 2):
                yy = np.clip(ys + shift[seg_start] + d, 0, gB.shape[0] - 1)
                c = float(np.abs(gA[ys] - gB[yy]).mean())
                if best is None or c < best - 1e-6:
                    best, bs = c, shift[seg_start] + d
            shift[seg_start:y] = bs
            seg_start = y
    rows = np.clip(np.arange(ha) + shift, 0, B.shape[0] - 1)
    B_aligned = B[rows]
    diff = cv2.absdiff(A, B_aligned).max(axis=2)
    diff = cv2.GaussianBlur(diff, (5, 5), 0)
    changed = diff > a.noise

    heat = cv2.applyColorMap(cv2.convertScaleAbs(diff, alpha=2.0), cv2.COLORMAP_INFERNO)
    cv2.imwrite(str(out / "heatmap.png"), heat)
    cv2.imwrite(str(out / "overlay.png"), cv2.addWeighted(A, 0.5, B[:ha] if B.shape[0] >= ha else A, 0.5, 0))

    # Regions: close small gaps so a changed headline becomes one box, then connected components.
    mask = changed.astype(np.uint8) * 255
    k = max(9, A.shape[1] // 90)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k * 2, k)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, 8)
    regions = []
    total = A.shape[0] * A.shape[1]
    for i in range(1, n):
        x, y, w, h, area = (int(v) for v in stats[i])
        if area < 150:
            continue
        intensity = float(diff[y:y + h, x:x + w][labels[y:y + h, x:x + w] == i].mean()) / 255
        fold_w = 2.0 if y < a.fold else 1.0
        impact = (area / total) * intensity * fold_w * 1000
        regions.append({"box": [x, y, w, h], "areaPct": round(area / total * 100, 2), "intensity": round(intensity, 3),
                        "aboveFold": y < a.fold, "impact": round(impact, 2), "category": categorise(A, B_aligned, (x, y, w, h))})
    # Each shift transition is a root cause: something at or just above this row changed height.
    for y2, s_from, s_to in transitions:
        y = y2 * 2
        delta = (s_to - s_from) * 2
        below = max(0, ha - y) / ha
        regions.append({"box": [0, max(0, y - 8), A.shape[1], 16], "areaPct": round(below * 100, 1), "intensity": None,
                        "aboveFold": y < a.fold, "impact": round(below * 40 * (2.0 if y < a.fold else 1.0) + abs(delta) / 4, 2),
                        "category": "layout/spacing",
                        "note": f"content from y≈{y} is shifted {'down' if delta > 0 else 'up'} {abs(delta)}px in the build: "
                                f"an element at or just above this line is {'taller' if delta > 0 else 'shorter'} or has more/less spacing"})
    regions.sort(key=lambda r: -r["impact"])
    regions = [r for r in regions if r["impact"] >= 0.3][: a.max_regions]  # below 0.3: anti-aliasing noise

    vis = B.copy()
    for rank, r in enumerate(regions, 1):
        x, y, w, h = r["box"]
        y_b = int(y + shift[min(y, ha - 1)])  # draw on the build's own coordinates
        y = y_b
        cv2.rectangle(vis, (x, y), (x + w, y + h), (0, 0, 255), 3)
        cv2.rectangle(vis, (x, max(0, y - 28)), (x + 34 + 9 * len(r["category"]), y), (0, 0, 255), -1)
        cv2.putText(vis, f"{rank} {r['category']}", (x + 4, max(18, y - 8)), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    cv2.imwrite(str(out / "regions.png"), vis)

    report = {
        "target": str(a.target), "build": str(a.build), "width": A.shape[1],
        "heights": {"target": ha, "build": hb, "differencePx": hb - ha},
        "ssim": round(s, 4), "changedPixelsRaw": round(raw_changed, 4), "changedPixelsAligned": round(float(changed.mean()), 4),
        "shifts": [{"atY": y * 2, "fromPx": f * 2, "toPx": t * 2} for y, f, t in transitions],
        "regions": regions, "provenance": "measured (pixels); region categories are inferred hints",
    }
    (out / "diff.json").write_text(json.dumps(report, indent=2))
    if a.json:
        print(json.dumps(report, indent=2))
        return
    print(f"SSIM {report['ssim']}   changed pixels {raw_changed * 100:.1f}% raw, {changed.mean() * 100:.1f}% after shift alignment   height Δ {hb - ha}px")
    for rank, r in enumerate(regions, 1):
        x, y, w, h = r["box"]
        print(f"{rank:>2}. impact {r['impact']:>7}  {r['category']:<15} at ({x},{y}) {w}×{h}  {'above fold' if r['aboveFold'] else ''}  {r.get('note', '')}")
    print(f"\nSaved heatmap.png, overlay.png, regions.png, diff.json to {out}/")


if __name__ == "__main__":
    main()
