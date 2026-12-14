"""Generate an original test recording with known motion: a slide with ease-out
(600 ms) and a fade with linear timing (400 ms). Used by run_all.py."""
import sys

import cv2
import numpy as np


def bez(p, x):
    t = np.linspace(0, 1, 2000)
    x1, y1, x2, y2 = p
    bx = 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t ** 2 * x2 + t ** 3
    by = 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t ** 2 * y2 + t ** 3
    return float(np.interp(x, bx, by))


def main(path):
    fps, w, h = 60, 640, 360
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
    for i in range(int(fps * 2.4)):
        t = i / fps * 1000
        f = np.full((h, w, 3), 245, np.uint8)
        p = bez((0, 0, 0.58, 1), min(1, max(0, (t - 200) / 600)))        # slide: 200-800ms ease-out
        x = int(60 + 120 * p)
        cv2.rectangle(f, (x, 60), (x + 180, 200), (40, 40, 40), -1)
        q = min(1, max(0, (t - 1400) / 400))                             # fade: 1400-1800ms linear
        f[260:330, 380:600] = (245 - q * (245 - 70)) * np.ones((70, 220, 3))
        vw.write(f)
    vw.release()


if __name__ == "__main__":
    main(sys.argv[1])
