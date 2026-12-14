#!/usr/bin/env python3
"""compare.py: put the reference and your output side by side and score the match.

Usage:
    python3 compare.py reference.png output.png [-o sidebyside.png]

Writes a side-by-side image so you can look at both at once, and prints a rough
score for each style axis (palette, brightness, contrast, edge density, whitespace).
The scores flag the weakest axis to fix first. They don't replace looking.
Needs Pillow:  pip install pillow
"""
import argparse

from PIL import Image, ImageFilter, ImageStat

from palette import dist, is_accent, load_pixels, quantize


def palette_distance(a, b, k=6):
    pa, pb = quantize(load_pixels([a]), k), quantize(load_pixels([b]), k)
    # For each reference colour (weighted by share), find the nearest output colour.
    d, missing = 0, []
    for rgb, share in pa:
        nearest = min(dist(rgb, o) for o, _ in pb)
        d += share * nearest
        if is_accent(rgb) and nearest > 40:
            missing.append("#%02x%02x%02x" % rgb)
    # d: 0 = identical, under 10 is a match, 25+ is a noticeably different palette
    return d, missing


def stats(path):
    # Normalise to the same WIDTH so element scale is comparable across shapes
    # (a tall full-page capture vs a 4:5 carousel); cap height so very long pages stay fast.
    im = Image.open(path).convert("L")
    w = 600
    im = im.resize((w, max(1, round(im.height * w / im.width))))
    if im.height > 2400:
        im = im.crop((0, 0, w, 2400))
    st = ImageStat.Stat(im)
    edges = ImageStat.Stat(im.filter(ImageFilter.FIND_EDGES)).mean[0]
    hist = im.histogram()
    bg_level = max(range(256), key=lambda i: hist[i])
    flat = sum(hist[max(0, bg_level - 6) : bg_level + 7]) / sum(hist)  # share of near-background pixels
    return {"brightness": st.mean[0], "contrast": st.stddev[0], "edges": edges, "whitespace": flat}


def verdict(ref, out, tol):
    diff = abs(ref - out) / (abs(ref) + 1e-6)
    return "match" if diff < tol else ("close" if diff < tol * 2 else "OFF")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("reference")
    ap.add_argument("output")
    ap.add_argument("-o", default="sidebyside.png")
    a = ap.parse_args()

    r, o = Image.open(a.reference).convert("RGB"), Image.open(a.output).convert("RGB")
    # Long full-page captures: show the first ~2 screens so the side-by-side stays readable.
    for name in ("r", "o"):
        im = locals()[name]
        if im.height > im.width * 2:
            im = im.crop((0, 0, im.width, im.width * 2))
        if name == "r":
            r = im
        else:
            o = im
    h = 900
    r = r.resize((int(r.width * h / r.height), h))
    o = o.resize((int(o.width * h / o.height), h))
    canvas = Image.new("RGB", (r.width + o.width + 24, h), (128, 128, 128))
    canvas.paste(r, (0, 0))
    canvas.paste(o, (r.width + 24, 0))
    canvas.save(a.o)

    pd, missing = palette_distance(a.reference, a.output)
    sr, so = stats(a.reference), stats(a.output)
    print(f"side-by-side saved: {a.o}\n")
    print(f"palette      distance {pd:6.1f}   {'match' if pd < 10 else 'close' if pd < 25 else 'OFF'}")
    if missing:
        print(f"             accent(s) missing from output: {', '.join(missing)}")
    for key, tol in (("brightness", 0.12), ("contrast", 0.2), ("edges", 0.3), ("whitespace", 0.2)):
        print(f"{key:<12} ref {sr[key]:6.2f}  out {so[key]:6.2f}   {verdict(sr[key], so[key], tol)}")
    print("\nedges = visual busyness (more edges = denser layout or more texture).")
    print("whitespace = share of the image that is plain background.")


if __name__ == "__main__":
    main()
