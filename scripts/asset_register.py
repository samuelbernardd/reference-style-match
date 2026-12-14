#!/usr/bin/env python3
"""asset_register.py: build or update the asset licensing register for a project.

    python3 asset_register.py path/to/project -o asset-register.csv
    python3 asset_register.py path/to/project -o asset-register.csv --merge   # keep your manual edits

Scans HTML, CSS, Liquid, JS/TS/JSX/TSX, Vue and Svelte files for:
  - web fonts (Google Fonts, Adobe/Typekit, Fontshare, @font-face files)
  - external scripts, stylesheets and CDN libraries
  - images, video, audio and icons (local files and remote URLs)
  - npm dependencies (licence read from node_modules when installed)

It writes one row per asset: asset, type, source, licence, permitted use, status, used in, notes.
Commercial typefaces (files or font-family names from references/font-alternatives.json) are marked
HIGH-RISK until you add licence evidence. Licences come only from evidence (package.json licence
fields, known font services). Everything
else is left UNRESOLVED for you to fill in. It never guesses a licence. With --merge, rows you've
already completed (status not UNRESOLVED) keep your values.
"""
import argparse
import csv
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import _fingerprint as F  # noqa: E402

EXTS = {".html", ".htm", ".css", ".scss", ".liquid", ".js", ".mjs", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".json"}
MEDIA = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif", ".svg", ".mp4", ".webm", ".mov", ".mp3", ".wav", ".ico", ".woff", ".woff2", ".ttf", ".otf"}
SKIP_DIRS = {"node_modules", ".git", "dist", "build", ".next", ".cache", "coverage", "verify", "captures"}
URL = re.compile(r"""(?:https?:)?//[^\s"'()<>`]+""")
FONT_FACE_SRC = re.compile(r"""url\(\s*['"]?([^'")]+\.(?:woff2?|ttf|otf))""", re.I)
LOCAL_REF = re.compile(r"""(?:src|href|url|srcset|poster|content)\s*[=(:]\s*['"]?([^'"\s)>(]+\.(?:jpe?g|png|webp|avif|gif|svg|mp4|webm|mov|mp3|ico|woff2?|ttf|otf))""", re.I)

KNOWN = [
    (r"fonts\.googleapis\.com|fonts\.gstatic\.com", "font", "Google Fonts", "SIL OFL 1.1 or Apache 2.0 (check each family's page)", "Web, print, commercial use allowed under the licence", "CHECK"),
    (r"fonts\.bunny\.net", "font", "Bunny Fonts (Google Fonts mirror)", "SIL OFL 1.1 or Apache 2.0 (check each family)", "As per each family's licence", "CHECK"),
    (r"use\.typekit\.net|p\.typekit\.net|fonts\.adobe\.com", "font", "Adobe Fonts", "Adobe Fonts licence (tied to an active Creative Cloud plan)", "Web use only while the subscription is active", "CHECK"),
    (r"api\.fontshare\.com", "font", "Fontshare (ITF)", "ITF Free Font Licence", "Free for personal and commercial use (check terms)", "CHECK"),
    (r"cdn\.shopify\.com", "image/asset", "Shopify CDN", "Depends on who uploaded the asset", "Confirm ownership", "UNRESOLVED"),
    (r"images\.unsplash\.com|plus\.unsplash\.com", "image", "Unsplash", "Unsplash Licence (Unsplash+ items have separate terms)", "Free use; can't sell unaltered copies or build a competing service", "CHECK"),
    (r"images\.pexels\.com", "image", "Pexels", "Pexels Licence", "Free use with restrictions (no identifiable-people endorsements etc.)", "CHECK"),
    (r"cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com", "library", "Public CDN", "Licence of the package served", "Check the package licence", "UNRESOLVED"),
    (r"googletagmanager\.com|google-analytics\.com", "script", "Google Analytics/Tag Manager", "Google terms of service", "Needs a privacy notice / consent where required", "CHECK"),
]


def classify_url(u):
    for pat, typ, src, lic, use, status in KNOWN:
        if re.search(pat, u):
            return typ, src, lic, use, status
    ext = pathlib.Path(u.split("?")[0]).suffix.lower()
    typ = "font" if ext in {".woff", ".woff2", ".ttf", ".otf"} else "image" if ext in {".jpg", ".jpeg", ".png", ".webp", ".avif", ".gif", ".svg"} \
        else "media" if ext in {".mp4", ".webm", ".mov", ".mp3"} else "script" if ext in {".js", ".mjs"} else "stylesheet" if ext == ".css" else "external"
    return typ, "Third-party URL", "", "", "UNRESOLVED"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("-o", "--out", default="asset-register.csv")
    ap.add_argument("--merge", action="store_true")
    a = ap.parse_args()
    root = pathlib.Path(a.project).resolve()
    rows = {}

    def add(asset, typ, source, licence, use, status, where, notes=""):
        k = asset
        if typ == "font" or re.search(r"\.(woff2?|ttf|otf)$", asset, re.I):
            c = F.commercial_font(asset, embedded=True)
            if c:
                status, licence = "HIGH-RISK", licence or "Commercial typeface: web licence required"
                notes = f"'{c}' is a commercial font. Provide a web licence, or switch to a measured free alternative (font_match.py). " + notes
        if k in rows:
            if where not in rows[k]["used_in"]:
                rows[k]["used_in"] += f"; {where}"
            return
        rows[k] = {"asset": asset, "type": typ, "source": source, "licence": licence or "UNKNOWN", "permitted_use": use or "",
                   "status": status, "used_in": where, "notes": notes}

    files = [p for p in root.rglob("*") if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(root).parts)]
    for p in files:
        rel = str(p.relative_to(root))
        if p.suffix.lower() in MEDIA:
            typ = "font" if p.suffix.lower() in {".woff", ".woff2", ".ttf", ".otf"} else "image/media"
            add(rel, typ, "Local file", "", "", "UNRESOLVED", rel, "Who made it? Owned, commissioned, licensed or stock?")
            continue
        if p.suffix.lower() not in EXTS or p.name in ("package-lock.json",) or p.stat().st_size > 2_000_000:
            continue
        text = p.read_text(errors="ignore")
        if p.name == "package.json":
            try:
                pkg = json.loads(text)
            except Exception:
                continue
            for dep, ver in {**pkg.get("dependencies", {}), **pkg.get("devDependencies", {})}.items():
                lic, status = "", "UNRESOLVED"
                pj = root / "node_modules" / dep / "package.json"
                if pj.exists():
                    try:
                        meta = json.loads(pj.read_text())
                        lic = meta.get("license") if isinstance(meta.get("license"), str) else (meta.get("license") or {}).get("type", "")
                        status = "OK" if lic and lic.upper() in {"MIT", "ISC", "BSD-2-CLAUSE", "BSD-3-CLAUSE", "APACHE-2.0", "0BSD", "MPL-2.0", "UNLICENSE", "CC0-1.0"} else "CHECK"
                    except Exception:
                        pass
                add(f"npm:{dep}@{ver}", "dependency", "npm", lic, "Per licence" if lic else "", status, rel,
                    "" if lic else "Install dependencies to read the licence, or check npmjs.com")
            continue
        for u in URL.findall(text):
            u = u.rstrip(".,;")
            if any(x in u for x in ("w3.org/", "schema.org", "xmlns", "localhost", "127.0.0.1", "example.com")):
                continue
            typ, src, lic, use, status = classify_url(u)
            if typ == "external" and not re.search(r"\.(js|css|woff2?|ttf|otf|jpe?g|png|webp|avif|gif|svg|mp4|webm)(\?|$)|fonts|cdn|images", u):
                continue  # plain links to other pages aren't assets
            add(u if u.startswith("http") else "https:" + u, typ, src, lic, use, status, rel)
        for fam in re.findall(r"font-family\s*:\s*['\"]?([^;,}'\"]+)", text, re.I):
            c = F.commercial_font(fam.strip(), embedded=False)
            if c:
                add(f"font-family: {fam.strip()}", "font", "CSS declaration", "", "", "HIGH-RISK", rel,
                    f"'{c}' is a commercial font. If it's self-hosted or loaded from a font service, it needs a web licence.")
        for m in FONT_FACE_SRC.findall(text):
            if not m.startswith("http"):
                add(m, "font", "Self-hosted font file", "", "", "UNRESOLVED", rel, "Font licences often limit web embedding: confirm a web licence")
        for m in LOCAL_REF.findall(text):
            if m.startswith(("http", "//", "data:")):
                continue
            target = (p.parent / m).resolve() if not m.startswith("/") else (root / m.lstrip("/"))
            key = str(target.relative_to(root)) if str(target).startswith(str(root)) and target.exists() else m
            add(key, "image/media" if not re.search(r"\.(woff2?|ttf|otf)$", m) else "font", "Local file", "", "", "UNRESOLVED", rel,
                "Who made it? Owned, commissioned, licensed or stock?" if target.exists() else "Referenced but missing from the project")

    out = pathlib.Path(a.out)
    if a.merge and out.exists():
        with out.open() as fh:
            for old in csv.DictReader(fh):
                if old["asset"] in rows and old.get("status") not in ("UNRESOLVED", "", None):
                    used = rows[old["asset"]]["used_in"]
                    rows[old["asset"]] = {**old, "used_in": used}
    fields = ["asset", "type", "source", "licence", "permitted_use", "status", "used_in", "notes"]
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in sorted(rows.values(), key=lambda r: ({"HIGH-RISK": 0, "UNRESOLVED": 1, "CHECK": 2}.get(r["status"], 3), r["type"], r["asset"])):
            w.writerow({k: r.get(k, "") for k in fields})
    counts = {}
    for r in rows.values():
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"{len(rows)} assets → {out}   " + "  ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
    if counts.get("HIGH-RISK"):
        print("HIGH-RISK rows: commercial fonts without licence evidence. Resolve before deployment.")
    if counts.get("UNRESOLVED"):
        print("UNRESOLVED rows need a source and licence before deployment.")


if __name__ == "__main__":
    main()
