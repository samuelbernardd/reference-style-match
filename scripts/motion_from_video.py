#!/usr/bin/env python3
"""motion_from_video.py: motion timing and easing from a screen recording.

    python3 motion_from_video.py recording.mp4 -o motion-video/
    python3 motion_from_video.py recording.mov --region 0,0,1,0.5    # top half only

What it does:
  1. Reads every frame (downscaled, greyscale) and measures frame-to-frame change.
  2. Splits the recording into motion events (stretches of change between still moments).
  3. For each event: start time, duration, where on screen it happened, and a progress curve
     (how far each frame is between the event's first and last frame).
  4. Fits that curve against common CSS easings and names the closest.
  5. Saves a contact sheet (start / 25% / 50% / 75% / end frames per event).

All of it is INFERRED from pixels, not read from code. Frame rate limits precision:
at 30 fps, timing is about ±33 ms. Scrolling by hand shows up as motion events too;
the 'kind' field separates full-screen scrolls from local animations.
Needs opencv-python and numpy.
"""
import argparse
import json
import pathlib

import cv2
import numpy as np

EASINGS = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
    "expo-out cubic-bezier(.16,1,.3,1)": (0.16, 1.0, 0.3, 1.0),
    "quart-out cubic-bezier(.25,1,.5,1)": (0.25, 1.0, 0.5, 1.0),
    "quint-in-out cubic-bezier(.83,0,.17,1)": (0.83, 0.0, 0.17, 1.0),
    "back-out cubic-bezier(.34,1.56,.64,1)": (0.34, 1.56, 0.64, 1.0),
    "material standard cubic-bezier(.2,0,0,1)": (0.2, 0.0, 0.0, 1.0),
}


def bezier_curve(p, n=200):
    x1, y1, x2, y2 = p
    t = np.linspace(0, 1, n)
    bx = 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t ** 2 * x2 + t ** 3
    by = 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t ** 2 * y2 + t ** 3
    return bx, by


def fit_easing(progress):
    """progress: array of 0..1 values sampled evenly in time. Returns ranked fits (rmse)."""
    tx = np.linspace(0, 1, len(progress))
    out = []
    for name, p in EASINGS.items():
        bx, by = bezier_curve(p)
        y = np.interp(tx, bx, by)
        out.append((float(np.sqrt(np.mean((y - progress) ** 2))), name))
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("-o", "--out", default="motion-video")
    ap.add_argument("--region", help="l,t,r,b as fractions to analyse only part of the frame")
    ap.add_argument("--threshold", type=float, default=0.0008, help="share of pixels that must change between frames to count as motion")
    ap.add_argument("--min-still", type=int, default=3, help="still frames that end an event")
    a = ap.parse_args()

    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(a.video)
    if not cap.isOpened():
        raise SystemExit(f"Could not open {a.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    frames, colour = [], []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if a.region:
            l, t, r, b = (float(v) for v in a.region.split(","))
            h, w = f.shape[:2]
            f = f[int(t * h):int(b * h), int(l * w):int(r * w)]
        scale = 320 / f.shape[1]
        small = cv2.resize(f, (320, max(1, int(f.shape[0] * scale))), interpolation=cv2.INTER_AREA)
        colour.append(small)
        frames.append(cv2.GaussianBlur(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY), (3, 3), 0))
    cap.release()
    if len(frames) < 3:
        raise SystemExit("Video too short.")

    # Share of pixels that changed noticeably between consecutive frames (robust to small elements).
    diffs = np.array([float((cv2.absdiff(frames[i], frames[i - 1]) > 4).mean()) for i in range(1, len(frames))])
    moving = diffs > a.threshold

    # Segment into events: runs of motion separated by >= min_still still frames.
    events, start, still = [], None, 0
    for i, m in enumerate(moving):
        if m:
            if start is None:
                start = i
            still = 0
        elif start is not None:
            still += 1
            if still >= a.min_still:
                events.append((start, i - still + 1))
                start, still = None, 0
    if start is not None:
        events.append((start, len(moving)))

    results, sheet_rows = [], []
    last = len(frames) - 1
    for n, (s, e) in enumerate(events):
        # Refine boundaries against the still frames before and after: easing tails move by
        # less than a pixel per frame and fall under the motion threshold, but they still
        # differ from the settled frame.
        pre = frames[max(0, s)]
        post = frames[min(last, e + a.min_still)]
        f0 = pre.astype(np.float32)
        f1 = post.astype(np.float32)
        mask = np.abs(f1 - f0) > 20
        if mask.sum() < 20:
            continue
        span = range(max(0, s - 2), min(last, e + a.min_still) + 1)
        # Per-pixel interpolation: 0 at the start frame, 1 at the settled frame. Linear for both
        # fades (intensity) and slides (pixels flip as an edge passes), so the curve shape is the easing.
        prog_all = np.array([float(np.clip((frames[i].astype(np.float32)[mask] - f0[mask]) / (f1[mask] - f0[mask]), 0, 1).mean()) for i in span])
        idx = list(span)
        lo = next((k for k, v in enumerate(prog_all) if v > 0.01), 0)
        hi = next((k for k, v in enumerate(prog_all) if v > 0.985), len(prog_all) - 1)
        s, e = idx[max(0, lo - 1)], idx[hi]
        prog = prog_all[max(0, lo - 1): hi + 1]
        if len(prog) < 3:
            continue
        prog = (prog - prog[0]) / max(1e-6, prog[-1] - prog[0])
        fits = fit_easing(prog)
        # Where on screen it happened, and is it a full-frame scroll or a local animation?
        mask = mask.astype(np.uint8)
        ys, xs = np.nonzero(mask)
        h, w = mask.shape
        bbox = [round(float(v), 2) for v in (xs.min() / w, ys.min() / h, xs.max() / w, ys.max() / h)] if len(xs) else None
        coverage = float(mask.mean())
        kind = "full-screen change (scroll or page transition)" if coverage > 0.45 else "local animation"
        dur = (e - s) / fps * 1000
        best, alt = fits[0], fits[1]
        results.append({
            "event": n + 1, "startMs": round(s / fps * 1000), "durationMs": round(dur), "precisionMs": round(1000 / fps),
            "kind": kind, "screenRegion": bbox, "areaChanged": round(coverage, 3),
            "easing": best[1], "fitError": round(best[0], 3), "runnerUp": alt[1],
            "confidence": "high" if best[0] < 0.04 and alt[0] - best[0] > 0.01 else "medium" if best[0] < 0.08 else "low",
            "provenance": "inferred from recording",
        })
        picks = [s + round((e - s) * q) for q in (0, 0.25, 0.5, 0.75, 1)]
        row = np.hstack([colour[min(p, len(colour) - 1)] for p in picks])
        cv2.putText(row, f"#{n + 1} {round(dur)}ms {best[1].split(' ')[0]}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1, cv2.LINE_AA)
        sheet_rows.append(row)

    if sheet_rows:
        wmax = max(r.shape[1] for r in sheet_rows)
        sheet = np.vstack([cv2.copyMakeBorder(r, 0, 4, 0, wmax - r.shape[1], cv2.BORDER_CONSTANT, value=(128, 128, 128)) for r in sheet_rows[:20]])
        cv2.imwrite(str(out / "contact-sheet.jpg"), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    report = {"video": a.video, "fps": round(fps, 2), "frames": len(frames), "events": results}
    (out / "motion-video.json").write_text(json.dumps(report, indent=2))
    for r in results:
        print(f'#{r["event"]:>2} at {r["startMs"]:>6}ms  {r["durationMs"]:>5}ms ±{r["precisionMs"]}  {r["easing"]:<42} ({r["confidence"]})  {r["kind"]}  region {r["screenRegion"]}')
    if not results:
        print("No motion events found. Try a lower --threshold.")
    print(f"\nSaved {out}/motion-video.json and contact-sheet.jpg")


if __name__ == "__main__":
    main()
