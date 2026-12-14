"""Shared helpers for the reference-style-match scripts."""
import json
import pathlib
import re

SCRIPTS = pathlib.Path(__file__).resolve().parent
WIDTHS = [375, 390, 430, 768, 1024, 1280, 1440, 1920]
HEIGHT_FOR = {375: 812, 390: 844, 430: 932, 768: 1024, 1024: 768, 1280: 800, 1440: 900, 1920: 1080}
MOBILE = {375, 390, 430}

CONSENT_BUTTON = re.compile(r"^(accept( all)?( cookies)?|allow all|agree|i agree|got it|ok|okay|accept & close)$", re.I)


def js(name):
    return (SCRIPTS / name).read_text()


def write_json(path, data):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str))


def launch(p, browser="chromium", **kw):
    return getattr(p, browser).launch(**kw)


_UA = {}


def user_agent(browser):
    """The browser's real user agent (headless marker kept) plus an identifying suffix: we don't disguise automation."""
    from _guard import USER_AGENT_SUFFIX
    k = browser.browser_type.name
    if k not in _UA:
        c = browser.new_context()
        base = c.new_page().evaluate("navigator.userAgent")
        c.close()
        _UA[k] = f"{base} {USER_AGENT_SUFFIX}"
    return _UA[k]


def new_page(browser, width, reduced_motion=None):
    ctx = browser.new_context(
        user_agent=user_agent(browser),
        viewport={"width": width, "height": HEIGHT_FOR.get(width, 900)},
        device_scale_factor=1,
        is_mobile=width in MOBILE and browser.browser_type.name == "chromium",
        has_touch=width in MOBILE,
        reduced_motion=reduced_motion or "no-preference",
    )
    return ctx, ctx.new_page()


def dismiss_consent(page):
    """Click an obvious consent 'accept' button if one is visible. Never touches anything else."""
    try:
        for b in page.locator("button, [role=button], a").all()[:300]:
            t = (b.inner_text(timeout=200) or "").strip()
            if CONSENT_BUTTON.match(t) and b.is_visible():
                b.click(timeout=1000)
                page.wait_for_timeout(400)
                return t
    except Exception:
        pass
    return None


def settle(page, scroll=True):
    """Wait for fonts and lazy content: scroll to the bottom and back."""
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:
        pass
    page.evaluate("document.fonts && document.fonts.ready")
    if scroll:
        page.evaluate("""async () => { const s = (ms) => new Promise(r => setTimeout(r, ms));
            for (let y = 0; y < document.documentElement.scrollHeight; y += innerHeight * 0.8) { scrollTo(0, y); await s(60); }
            scrollTo(0, 0); await s(200); }""")


def phash(img_bgr):
    """64-bit perceptual hash (DCT) of an image, as hex. Robust to resizing and mild compression."""
    import cv2
    import numpy as np
    g = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2GRAY) if img_bgr.ndim == 3 else img_bgr
    g = cv2.resize(g, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    d = cv2.dct(g)[:8, :8]
    bits = (d > np.median(d[1:].ravel())).ravel()
    return "%016x" % int("".join("1" if b else "0" for b in bits), 2)


def hamming(a, b):
    return bin(int(a, 16) ^ int(b, 16)).count("1")


def screenshot_crops(page, selector="img, picture, video, [style*='background-image']", limit=40):
    """Perceptual hashes of rendered media, from screen pixels only (nothing is downloaded)."""
    import cv2
    import numpy as np
    out = []
    for el in page.locator(selector).all()[:limit]:
        try:
            box = el.bounding_box()
            if not box or box["width"] < 48 or box["height"] < 48:
                continue
            buf = el.screenshot(timeout=2000)
            img = cv2.imdecode(np.frombuffer(buf, np.uint8), cv2.IMREAD_COLOR)
            out.append({"w": round(box["width"]), "h": round(box["height"]), "phash": phash(img)})
        except Exception:
            continue
    return out
