"""Write the public demo of App Store Wrapped: the developer's own story, in English, as a page anyone can tap
through. It goes to docs/demo/index.html, and `build_wrapped_repo.py` publishes it on the Wrapped repository's
GitHub Pages site.

    python3 -I tools/public_demo.py [--app APP_ID] [--year 2026]

It reads the configured app's local App Store Connect data, like `audit.py wrapped --story`, and removes what
the public version leaves out: the review the story quotes, and the number of countries (the text that says it
and the count in the page's data). What stays is what the README already shows: percentages, a duration, a
multiple of an average day and the rating. Read the page before you commit it.
"""

import argparse
import datetime as dt
import html
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "demo", "index.html")
SITE = "https://nicovlr.github.io/app-store-wrapped/"
REPO = "https://github.com/nicovlr/app-store-wrapped"


def redact(card: dict) -> dict:
    """The card as the public demo shows it: no quoted review, no number of countries."""
    facts = card.get("facts") or {}
    if "rating" in facts:
        facts["rating"]["quote"] = None
        facts["rating"]["text"] = "Average rating."      # the default text names how many storefronts rate it
    if "world" in facts:
        facts["world"]["text"] = ""
        facts["world"]["count"] = None
    persona = facts.get("persona")
    if persona and persona["key"] in ("globetrotter", "newcomer") and any(c.isdigit() for c in persona["why"]):
        raise SystemExit("the personality sentence counts countries: " + persona["why"])
    return card


def head(card: dict) -> str:
    title = f"{card['app']}'s App Store Wrapped {card.get('year') or ''}".strip()
    text = ("Tap through a real App Store Wrapped, made by the App Store Wrapped skill for Claude Code and Codex "
            "from the app's own App Store Connect data, in percentages only. Make yours.")
    tags = [
        f'<meta name="description" content="{html.escape(text)}">',
        f'<link rel="canonical" href="{SITE}demo/">',
        '<meta property="og:type" content="website">',
        f'<meta property="og:title" content="{html.escape(title)}">',
        f'<meta property="og:description" content="{html.escape(text)}">',
        f'<meta property="og:url" content="{SITE}demo/">',
        f'<meta property="og:image" content="{SITE}images/social.png">',
        '<meta name="twitter:card" content="summary_large_image">',
        "<style>.make{position:fixed;z-index:30;right:18px;top:14px;font:800 15px/1 system-ui,-apple-system,"
        "sans-serif;letter-spacing:-.01em;color:#f2ede2;background:#15130f;padding:11px 14px;text-decoration:none}"
        ".make:hover{background:#000}@media (max-width:820px){.make{display:none}}"
        ".final .make-final{display:inline-block;margin-top:14px;font:800 17px/1 system-ui,-apple-system,"
        "sans-serif;color:inherit}</style>",
    ]
    return "\n".join(tags)


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--app", help="App Store app id (default: the first configured app)")
    ap.add_argument("--year", type=int, default=dt.date.today().year)
    args = ap.parse_args(argv)
    sys.path.insert(0, os.path.join(ROOT, "skills", "app-store-audit", "scripts"))
    from app_store_audit import config as C, motion as MO, wrapped as W
    cfg = C.load()
    app = next((a for a in cfg.apps if str(a.app_id) == str(args.app)), cfg.apps[0]) if args.app else cfg.apps[0]
    card = redact(W.card_data(cfg, app, lang="en", period="year", year=args.year))
    if not card.get("end") or card.get("error"):
        print("no data for that year", file=sys.stderr)
        return 1
    card["year"] = args.year
    page = MO.page(card, MO.film_data(card, "story"))
    page = page.replace("</title>", "</title>\n" + head(card), 1)
    link = f'<a class="make" href="{REPO}">Make yours: get the skill →</a>'
    page = page.replace('<div class="stage">', link + '\n<div class="stage">', 1)
    page = page.replace('<p class="status" id="status"></p>',
                        f'<p class="status" id="status"></p><a class="make-final" href="{REPO}">'
                        'Make yours with the skill for Claude Code and Codex →</a>', 1)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(page)
    print(f"demo: {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
