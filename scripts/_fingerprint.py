"""Code fingerprints for the originality check.

Only one-way HASHES are kept, never the code itself, so a capture never stores a reference's
source. The same normalisation runs on the reference (what its pages served) and the build
(what it serves, plus its source files), so the hashes are comparable.

  css_blocks    hash of each declaration block with 4+ declarations (sorted, minified):
                catches copied CSS even when selectors or class names were renamed
  css_shapes    the same blocks with colour values masked: catches copied CSS that was only recoloured
  css_rules     hash of selector + declarations: catches verbatim copies
  keyframes     hash of each @keyframes body (name removed): catches copied animation sequences
  classes       distinctive class names (BEM-style, prefixed or long): catches copied markup/CSS naming
  js_shingles   hashes of 20-token windows of first-party JavaScript (comments/whitespace removed;
                library files with licence banners are skipped)
"""
import hashlib
import re

LIB_URL = re.compile(r"jquery|gsap|scrolltrigger|swiper|splide|slick|lenis|locomotive|three(\.min)?\.js|lottie|bootstrap|tailwind|"
                     r"normalize|reset\.css|fontawesome|font-awesome|alpine|htmx|react(-dom)?\.|vue(\.global)?|polyfill|analytics|gtag|"
                     r"googletagmanager|hotjar|klaviyo|recaptcha|stripe|paypal|shopify_pay|cdn\.jsdelivr|unpkg|cdnjs|fonts\.googleapis", re.I)
COMMON_CLASSES = set("""container wrapper wrap inner outer content header footer section button btn active hidden visible
row column col grid flex item items list link links menu nav navbar navigation title subtitle heading text image img icon
logo card cards hero banner modal overlay open close show hide small large medium primary secondary selected disabled
sr-only visually-hidden clearfix pull-left pull-right text-center""".split())


COLOR = re.compile(r"#[0-9a-f]{3,8}\b|(?:rgba?|hsla?|oklch|oklab|lab|lch|color)\([^)]*\)")


def h(s):
    return hashlib.sha1(s.encode()).hexdigest()[:12]


def _strip_css(text):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\s+", " ", text.lower())
    return re.sub(r"\s*([{}:;,>])\s*", r"\1", text)


def css_fingerprint(text):
    t = _strip_css(text)
    out = {"css_blocks": set(), "css_shapes": set(), "css_rules": set(), "keyframes": set(), "classes": set()}
    for m in re.finditer(r"@(?:-webkit-)?keyframes\s*[^{]+\{((?:[^{}]*\{[^{}]*\})+)\}", t):
        out["keyframes"].add(h(m.group(1)))
    for sel, body in re.findall(r"([^{}@;]+)\{([^{}]*)\}", t):
        decls = sorted(d for d in body.split(";") if ":" in d)
        if len(decls) >= 4:
            out["css_blocks"].add(h(";".join(decls)))
            # Same block with colours masked: catches copied CSS that was only recoloured.
            out["css_shapes"].add(h(COLOR.sub("c", ";".join(decls))))
            out["css_rules"].add(h(sel.strip() + "{" + ";".join(decls)))
        for c in re.findall(r"\.(-?[a-z_][\w-]*)", sel):
            if distinctive_class(c):
                out["classes"].add(c)
    return out


def distinctive_class(c):
    if c in COMMON_CLASSES or len(c) < 6:
        return False
    if re.match(r"^(is|has|js|u|w|h|m|p|mt|mb|px|py|text|bg|flex|grid|col|sm|md|lg|xl)-", c):
        return False  # state classes and utility frameworks (Tailwind-like) are shared by everyone
    return "__" in c or "--" in c or bool(re.search(r"\d", c)) or len(c) >= 12 or c.count("-") >= 2


def js_fingerprint(text, n=20):
    if text.lstrip().startswith("/*!") or "@license" in text[:2000]:
        return set()
    t = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    t = re.sub(r"(?<![:\"'])//[^\n]*", " ", t)
    toks = re.findall(r"[A-Za-z_$][\w$]*|\d+(?:\.\d+)?|[^\s\w]", t)
    if len(toks) < n:
        return set()
    return {h(" ".join(toks[i:i + n])) for i in range(0, len(toks) - n + 1)}


def text_shingles(text, n=8, cap=40000):
    """One-way hashes of 8-word windows of visible text: enough to detect copied copy, no text stored."""
    w = re.findall(r"[a-z0-9']+", text.lower())
    return sorted({h(" ".join(w[i:i + n])) for i in range(len(w) - n + 1)})[:cap]


def word_hashes(text):
    """One-way hashes of individual words: lets the brand-term check run without storing text."""
    return sorted({h(w) for w in re.findall(r"[a-z0-9']+", text.lower())})


def merge(fps):
    out = {"css_blocks": set(), "css_shapes": set(), "css_rules": set(), "keyframes": set(), "classes": set(), "js_shingles": set()}
    for f in fps:
        for k, v in f.items():
            out.setdefault(k, set()).update(v)
    return out


def to_json(fp, cap=30000):
    return {k: sorted(v)[:cap] for k, v in fp.items()}


def from_json(d):
    return {k: set(v) for k, v in (d or {}).items()}


TEMPLATE_JS = r"""() => {
  const meta = (n) => document.querySelector(`meta[name="${n}"]`)?.content || null;
  const links = [...document.querySelectorAll('link[href],script[src]')].map(e => e.href || e.src);
  const wpTheme = (links.join(' ').match(/wp-content\/themes\/([\w-]+)/) || [])[1] || null;
  const sh = window.Shopify && window.Shopify.theme ? { name: Shopify.theme.name, schema: Shopify.theme.schema_name || null,
      themeStoreId: Shopify.theme.theme_store_id || null } : null;
  let sq = null; try { sq = window.Static && Static.SQUARESPACE_CONTEXT ? { templateId: Static.SQUARESPACE_CONTEXT.templateId || null } : null; } catch (e) {}
  return {
    generator: meta('generator'),
    shopifyTheme: sh,
    wordpressTheme: wpTheme,
    webflow: !!document.documentElement.getAttribute('data-wf-site'),
    framer: !!document.querySelector('[data-framer-name],[data-framer-component-type]'),
    wix: /wix\.com|wixstatic/.test(links.join(' ')),
    squarespace: sq,
    themeforestHints: /themeforest|envato/i.test(document.documentElement.innerHTML.slice(0, 200000)),
  };
}"""

# Shopify's free themes (from the Shopify theme store). Others with a theme_store_id are paid.
SHOPIFY_FREE = {"dawn", "refresh", "sense", "craft", "crave", "studio", "taste", "colorblock", "ride", "origin", "publisher",
                "spotlight", "trade", "horizon", "debut", "simple", "brooklyn", "minimal", "supply", "venture", "boundless",
                "narrative", "express"}


def template_verdict(t):
    """Return (platform/template description, paid: True/False/None)."""
    if not t:
        return None, None
    if t.get("shopifyTheme"):
        s = t["shopifyTheme"]
        name = (s.get("schema") or s.get("name") or "").strip()
        if s.get("themeStoreId"):
            return f"Shopify theme '{name}' (theme store #{s['themeStoreId']})", name.lower() not in SHOPIFY_FREE
        return f"Shopify theme '{name}' (custom or unlisted)", None
    if t.get("wordpressTheme"):
        return f"WordPress theme '{t['wordpressTheme']}'", True if t.get("themeforestHints") else None
    if t.get("themeforestHints"):
        return "ThemeForest/Envato template hints", True
    for k, label in (("webflow", "Webflow"), ("framer", "Framer"), ("wix", "Wix"), ("squarespace", "Squarespace")):
        if t.get(k):
            return f"{label} site (template may be a paid marketplace template)", None
    if t.get("generator"):
        return f"generator: {t['generator']}", None
    return None, None


_COMMERCIAL = None
# Commonly pre-installed system fonts: naming them in a CSS stack embeds nothing (no licence issue).
SYSTEM_FONTS = {"helvetica", "helveticaneue", "timesnewroman", "sfpro", "baskerville", "didot", "futura", "gillsans", "avenir",
                "frutiger", "myriad", "rockwell", "sfmono"}


def _norm(s):
    return re.sub(r"[^a-z0-9]", "", s.lower())


def commercial_font(name, embedded):
    """Return the commercial family a font name or file refers to, or None.

    embedded=True for font FILES (always counts); False for CSS family names, where well-known
    system fonts (Helvetica, Futura…) are skipped because naming them doesn't ship the font.
    """
    global _COMMERCIAL
    if _COMMERCIAL is None:
        import json
        import pathlib
        data = json.loads((pathlib.Path(__file__).resolve().parent.parent / "references" / "font-alternatives.json").read_text())
        _COMMERCIAL = sorted(data["commercial"], key=len, reverse=True)
    n = _norm(pathlib_stem(name))
    for c in _COMMERCIAL:
        nc = _norm(c)
        if nc and (n == nc or n.startswith(nc)):
            if not embedded and nc in SYSTEM_FONTS:
                return None
            return c
    return None


def pathlib_stem(name):
    return re.sub(r"\.(woff2?|ttf|otf)$", "", name.split("/")[-1], flags=re.I)
