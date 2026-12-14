#!/usr/bin/env python3
"""palette.py: sample the real colour palette from a screenshot.

Usage:
    python3 palette.py reference.png            # 8 colours
    python3 palette.py reference.png -k 10      # more colours
    python3 palette.py a.png b.png --json       # several screenshots, JSON out

Prints each colour's hex value, its share of the image, and a role guess
(background / surface / text / accent). It also prints the WCAG contrast of the
likely text colour on the likely background.
Needs Pillow:  pip install pillow
"""
import argparse
import colorsys
import json
import sys

from PIL import Image


def load_pixels(paths, max_side=400, crop=None):
    """Load pixels from one or more images. Transparent pixels are dropped, not counted as black.

    crop: (left, top, right, bottom) as fractions 0-1, e.g. (0, 0, 1, 0.3) for the top 30%.
    """
    px = []
    for p in paths:
        im = Image.open(p)
        if crop:
            w, h = im.size
            im = im.crop((int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h)))
        im = im.convert("RGBA")
        im.thumbnail((max_side, max_side))
        get = getattr(im, "get_flattened_data", None) or im.getdata
        px.extend((r, g, b) for r, g, b, a in get() if a >= 128)
    if not px:
        sys.exit("No opaque pixels found: is the image fully transparent?")
    return px


def is_accent(rgb):
    """Saturated AND mid-lightness. Near-whites and near-blacks can read as 'saturated'
    in HLS without looking like an accent at all."""
    h, l, s = colorsys.rgb_to_hls(*(v / 255 for v in rgb))
    return s > 0.45 and 0.15 < l < 0.88


def dist(a, b):
    return sum((x - y) ** 2 for x, y in zip(a, b)) ** 0.5


def quantize(pixels, k, merge=14):
    """Median-cut into 4k clusters, merge near-duplicates, keep the top k.

    Over-clustering first keeps small but distinct accents (a button colour)
    from being swallowed by the background.
    """
    strip = Image.new("RGB", (len(pixels), 1))
    strip.putdata(list(pixels))
    n = min(256, k * 4)
    q = strip.quantize(colors=n, method=Image.Quantize.MEDIANCUT)
    pal = q.getpalette()
    total = len(pixels)
    merged = []  # [rgb, count]
    for c, i in sorted(q.getcolors(n), reverse=True):
        rgb = tuple(pal[i * 3 : i * 3 + 3])
        for m in merged:
            if dist(m[0], rgb) < merge:
                m[1] += c
                break
        else:
            merged.append([rgb, c])
    merged.sort(key=lambda m: -m[1])
    # Reserve slots for saturated accents even if they are tiny.
    base = merged[: k]
    accents = [m for m in merged[k:] if is_accent(m[0]) and m[1] / total > 0.001][:2]
    if accents:
        base = merged[: k - len(accents)] + accents
    return [(rgb, c / total) for rgb, c in base]


def lum(rgb):
    def ch(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def hexify(rgb):
    return "#%02x%02x%02x" % rgb


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("images", nargs="+")
    ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--crop", help="region as fractions l,t,r,b, e.g. 0,0,1,0.3 for the top 30%%")
    a = ap.parse_args()
    crop = tuple(float(v) for v in a.crop.split(",")) if a.crop else None

    colours = quantize(load_pixels(a.images, crop=crop), a.k)
    bg = colours[0][0]
    out = []
    for rgb, share in colours:
        h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in rgb))
        if rgb == bg:
            role = "background"
        elif is_accent(rgb):
            role = "accent"
        elif contrast(rgb, bg) >= 4.5:
            role = "text"
        else:
            role = "surface / muted"
        out.append({"hex": hexify(rgb), "share": round(share * 100, 1), "role": role,
                    "saturation": round(s, 2), "lightness": round(l, 2)})

    texts = [c for c in out if c["role"] == "text"]
    warnings = []
    if colours[0][1] < 0.2:
        warnings.append("No dominant background (top colour under 20%): this looks photo- or gradient-heavy. "
                        "Use --crop on a UI area, or extract-tokens.js on the live page, for reliable UI colours.")
    if len(colours) == 1:
        warnings.append("Only one colour found: the image is flat or tiny.")
    summary = {
        "warnings": warnings,
        "mode": "dark" if lum(bg) < 0.2 else "light",
        "text_on_bg_contrast": round(contrast(tuple(int(texts[0]["hex"][i : i + 2], 16) for i in (1, 3, 5)), bg), 2)
        if texts else None,
    }

    if a.json:
        json.dump({"palette": out, "summary": summary}, sys.stdout, indent=2)
        print()
        return
    for c in out:
        print(f'{c["hex"]}  {c["share"]:5.1f}%  {c["role"]}')
    print(f'\nmode: {summary["mode"]}   text/bg contrast: {summary["text_on_bg_contrast"]}')
    for w in warnings:
        print(f"warning: {w}")


if __name__ == "__main__":
    main()
