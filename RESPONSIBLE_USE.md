# Responsible Use Policy

Reference Style Match is a design-analysis toolkit. It helps you understand **why** a design works and build **your own original work**, or recreate sites and designs **you own or have permission to reproduce**.

By using this skill or its scripts you agree to this policy. The scripts ask you to accept it once per version (interactively, with `--accept-terms`, or with `RSM_ACCEPT_TERMS=1`).

## Intended use

- Studying design principles: hierarchy, spacing, typography, colour roles, motion character
- Building original websites and designs informed by one or more references
- Recreating or rebuilding your **own** website or design, or one you have written permission to reproduce
- Auditing your own builds: accessibility, responsiveness, performance, originality

## Prohibited use

You must not use this software to:

1. Replicate a third-party website and change its branding
2. Copy proprietary HTML, CSS, JavaScript or other code
3. Use fonts, photography, illustrations, video or other assets without a licence that covers your use
4. Recreate a paid template or theme to avoid buying it
5. Impersonate any person, brand or organisation, including look-alike login, checkout, payment or "official" pages, phishing, or anything designed to deceive
6. Access content behind logins, paywalls or bot protections you're not authorised to pass, or ignore robots.txt, text-and-data-mining reservations or a site's terms of use
7. Collect personal data from websites, or use captures for anything other than private design analysis
8. Break any law, including copyright, trademark, passing off, consumer protection, privacy and computer misuse laws, wherever you or the site's owner are

## Built-in safeguards (good-faith measures, not guarantees)

| Safeguard | What it does |
|---|---|
| Terms acceptance | Scripts that access websites won't run until this policy is accepted (recorded per version) |
| robots.txt | Checked for the `ReferenceStyleMatch` user agent and `*`; disallowed pages stop the run |
| TDM reservations | `/.well-known/tdmrep.json` and `<meta name="tdm-reservation" content="1">` stop the run |
| AI opt-outs | `noai` / `noimageai` in robots meta tags or `X-Robots-Tag` headers stop the run |
| Honest identification | The real browser user agent (headless marker kept) plus `ReferenceStyleMatch/<version>`. Automation isn't disguised |
| Rate limiting | At least 2 seconds between page loads on remote sites by default |
| Permission records | Authorised Recreation mode and any override of the stops above require a filled-in `templates/permissions-record.md` |
| Data minimisation | Reference text and code are stored only as one-way hashes; images only as perceptual hashes. Screenshots stay on your machine |
| No asset downloads | Reference images, fonts and media are never downloaded or saved as files |
| Risk review | `originality.py` reports the 12-row IP risk matrix with evidence before you deploy |
| Audit log | Each run appends to `run-log.jsonl`: what ran, against which URL, the access checks, the mode and permission |

These safeguards can be bypassed by someone set on misusing the software. Doing so breaches this policy, and **responsibility for that use rests entirely with the user.**

## Your responsibilities

- You're solely responsible for what you capture, build, publish and deploy, and for having the rights to do so.
- A permissions record documents what you state; the software can't verify it. Don't record permissions you don't have.
- Risk reports are **measurements, not legal advice**. A clean report isn't clearance. Consult a qualified lawyer for legal questions.
- Keep captures private. Don't redistribute screenshots of third-party sites.

## Rights holders

If you believe this project, or something built with it, infringes your rights, see [SECURITY.md](SECURITY.md) for how to reach the maintainer. Infringing use by third parties is their responsibility, but reports help improve the safeguards.

## Changes

This policy may be updated with new versions. A new version asks for acceptance again.
