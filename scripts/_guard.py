"""Responsible-use guardrails shared by the scripts.

  accept_terms()       one-time acceptance of RESPONSIBLE_USE.md (interactive, --accept-terms, or
                       RSM_ACCEPT_TERMS=1), recorded per version in ~/.config/reference-style-match/
  access_check()       before touching a remote site: robots.txt (for our user agent), text-and-data-mining
                       reservations (TDMRep /.well-known/tdmrep.json, <meta name="tdm-reservation">),
                       "noai"/"noimageai" robots directives. Any of these stops the run unless the user
                       supplies a valid permissions record for the site.
  RateLimiter          minimum delay between page loads on remote hosts
  load_permissions()   validates a filled-in permissions record (required for Authorised mode)
  log_run()            appends an audit entry (what ran, against what, under which mode/permission)

None of this is legal advice. These are good-faith technical measures, not proof of compliance.
"""
import datetime
import hashlib
import json
import os
import pathlib
import re
import sys
import time
import urllib.parse
import urllib.robotparser

VERSION = "3.2.0"
UA_TOKEN = "ReferenceStyleMatch"
USER_AGENT_SUFFIX = f"{UA_TOKEN}/{VERSION} (design analysis; respects robots.txt and TDM reservations)"
ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIG = pathlib.Path(os.environ.get("RSM_CONFIG_DIR", pathlib.Path.home() / ".config" / "reference-style-match"))

TERMS_SUMMARY = f"""
Reference Style Match {VERSION}: responsible use (full text: RESPONSIBLE_USE.md)

  This toolkit analyses design so you can build ORIGINAL work, or recreate sites you own or may reproduce.
  By continuing you agree that YOU are responsible for how you use it, and that you will NOT use it to:
    - replicate a third-party website and change its branding
    - copy proprietary HTML, CSS or JavaScript
    - use paid fonts, photography or illustrations without a licence
    - recreate a paid template to avoid buying it
    - impersonate any person or organisation, or bypass logins, paywalls, bot checks or site terms
  The tools stop on robots.txt disallows and text-and-data-mining reservations unless you hold permission.
  Risk reports are measurements, NOT legal advice or clearance. Provided "as is", without warranty (MIT).
"""


def accept_terms(flag=False):
    marker = CONFIG / f"accepted-{VERSION}"
    if marker.exists():
        return
    if flag or os.environ.get("RSM_ACCEPT_TERMS") == "1":
        _record_acceptance(marker, "flag/env")
        return
    print(TERMS_SUMMARY, file=sys.stderr)
    if sys.stdin.isatty():
        ans = input('Type "I agree" to continue: ').strip().lower()
        if ans == "i agree":
            _record_acceptance(marker, "interactive")
            return
    print("Not accepted. Re-run with --accept-terms (or RSM_ACCEPT_TERMS=1) once you've read RESPONSIBLE_USE.md.", file=sys.stderr)
    sys.exit(4)


def _record_acceptance(marker, how):
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(json.dumps({"version": VERSION, "accepted": datetime.datetime.now().isoformat(timespec="seconds"), "how": how}))
    except OSError:
        pass  # read-only home: acceptance still applies to this run


def is_local(url):
    if os.environ.get("RSM_TEST_REMOTE") == "1":  # test hook: treat a local test server as a remote site
        return urllib.parse.urlparse(url).scheme == "file"
    p = urllib.parse.urlparse(url)
    return p.scheme == "file" or (p.hostname or "") in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or (p.hostname or "").endswith(".local")


# ---------------------------------------------------------------- permissions
REQUIRED_FIELDS = ["What is being recreated", "Owner", "Permission stated by", "Date", "Scope"]


def load_permissions(path):
    """Parse templates/permissions-record.md once filled in. Exits with a clear message if invalid."""
    if not path:
        sys.exit("Authorised mode needs --permissions <filled-in permissions-record.md> (see templates/). "
                 "If you can't fill it in with confidence, use Original Design mode.")
    p = pathlib.Path(path)
    if not p.is_file():
        sys.exit(f"Permissions record not found: {path}")
    text = p.read_text()
    fields = {}
    for line in text.splitlines():
        m = re.match(r"\|\s*([^|]+?)\s*\|\s*([^|]*?)\s*\|\s*$", line)
        if m and not set(m.group(1)) <= set("-: "):
            fields[m.group(1).strip()] = m.group(2).strip()
    missing = [f for f in REQUIRED_FIELDS if not fields.get(f) or fields[f].startswith("(")]
    if missing:
        sys.exit(f"Permissions record incomplete: fill in {', '.join(missing)} in {path}.")
    return {"file": str(p), "sha256": hashlib.sha256(text.encode()).hexdigest()[:16], "owner": fields["Owner"],
            "scope": fields["Scope"], "stated_by": fields["Permission stated by"]}


# ---------------------------------------------------------------- access checks
def _get(request, url, timeout=10000):
    try:
        r = request.get(url, timeout=timeout, fail_on_status_code=False)
        return r.status, r.text() if r.status < 400 else "", r.headers
    except Exception:
        return None, "", {}


def access_check(request, url, permissions=None, user_agent="*"):
    """Robots + TDM + noai checks before automated access. Returns a report dict; exits if blocked."""
    report = {"url": url, "local": is_local(url), "robots": "n/a", "tdm": "n/a", "noai": "n/a", "permission": bool(permissions)}
    if report["local"]:
        report.update(robots="local", tdm="local", noai="local")
        return report
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    blocks = []

    status, body, _ = _get(request, base + "/robots.txt")
    if status and status < 400 and body:
        rp = urllib.robotparser.RobotFileParser()
        rp.parse(body.splitlines())
        ok = rp.can_fetch(UA_TOKEN, url) and rp.can_fetch(user_agent, url)
        report["robots"] = "allowed" if ok else "disallowed"
        if not ok:
            blocks.append("robots.txt disallows automated access to this page")
    else:
        report["robots"] = "none" if status in (404, 410) else f"unavailable ({status})"

    status, body, _ = _get(request, base + "/.well-known/tdmrep.json")
    if status and status < 400 and body.strip().startswith("["):
        try:
            rules = json.loads(body)
            path = p.path or "/"
            for r in rules:
                loc = r.get("location", "/*").rstrip("*")
                if path.startswith(loc) and str(r.get("tdm-reservation")) == "1":
                    blocks.append("site reserves text-and-data-mining rights (TDMRep)")
                    report["tdm"] = "reserved"
                    break
            else:
                report["tdm"] = "not reserved"
        except ValueError:
            report["tdm"] = "unreadable"
    else:
        report["tdm"] = "none"

    report["blocks"] = blocks
    if blocks and not permissions:
        stop(report)
    return report


def page_level_check(page, report, permissions=None, response=None):
    """After load: <meta name=tdm-reservation>, <meta name=robots content=noai>, X-Robots-Tag headers."""
    if report.get("local"):
        return report
    found = page.evaluate("""() => {
      const m = (n) => [...document.querySelectorAll(`meta[name="${n}" i]`)].map(e => (e.content || '').toLowerCase());
      return { tdm: m('tdm-reservation'), robots: [...m('robots'), ...m('ccbot'), ...m('gptbot')] };
    }""")
    hdr = ""
    if response is not None:
        try:
            hdr = (response.headers.get("x-robots-tag") or "").lower()
        except Exception:
            pass
    blocks = []
    if any(v.strip() == "1" for v in found["tdm"]):
        blocks.append("page reserves text-and-data-mining rights (<meta name=tdm-reservation content=1>)")
        report["tdm"] = "reserved"
    if any(re.search(r"\bnoai\b|\bnoimageai\b", v) for v in found["robots"]) or re.search(r"\bnoai\b|\bnoimageai\b", hdr):
        blocks.append("page opts out of AI use (noai / noimageai)")
        report["noai"] = "opted out"
    else:
        report["noai"] = "none"
    report.setdefault("blocks", []).extend(blocks)
    if blocks and not permissions:
        stop(report)
    return report


def stop(report):
    msg = ["", "STOPPED: " + "; ".join(report.get("blocks", [])) + f"  ({report['url']})",
           "Respecting the site's signals. Options:",
           "  - Use screenshots you're entitled to use instead (palette.py, compare.py, visual analysis).",
           "  - If it's your site or you have permission, pass --permissions <filled-in permissions-record.md>."]
    print("\n".join(msg), file=sys.stderr)
    sys.exit(5)


class RateLimiter:
    def __init__(self, min_delay):
        self.min_delay, self.last = min_delay, 0.0

    def wait(self, url):
        if is_local(url) or self.min_delay <= 0:
            return
        gap = time.time() - self.last
        if gap < self.min_delay:
            time.sleep(self.min_delay - gap)
        self.last = time.time()


# ---------------------------------------------------------------- audit log
def log_run(out_dir, tool, **data):
    entry = {"time": datetime.datetime.now().isoformat(timespec="seconds"), "tool": tool, "version": VERSION, **data}
    p = pathlib.Path(out_dir) / "run-log.jsonl"
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a") as fh:
            fh.write(json.dumps(entry, default=str) + "\n")
    except OSError:
        pass
    return entry


def add_args(ap, remote=True, permissions=True):
    ap.add_argument("--accept-terms", action="store_true", help="accept RESPONSIBLE_USE.md (recorded once per version)")
    if permissions:
        ap.add_argument("--permissions", help="filled-in templates/permissions-record.md (required for authorised mode / "
                                              "sites that block automated access)")
    if remote:
        ap.add_argument("--delay", type=float, default=2.0, help="minimum seconds between page loads on remote sites (default 2)")
