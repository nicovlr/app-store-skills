"""The Wrapped in motion: the data a film shows, the page that plays it, and the export to PNG and MP4.

The drawing itself is motion.js (one timeline on a canvas). This module only prepares already formatted text and
percentages for it, so the page never sees a count unless the user asked for counts.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import os
import re
from html import escape
from typing import Dict, List, Optional

from . import analysis as A
from . import browser as B
from . import wrapped as WR

ACCENT = WR.ACCENT
SIZES = {"card": (WR.W, WR.H), "story": (WR.SW, WR.SH)}
HEX = re.compile(r"#[0-9a-fA-F]{6}")


def counter(text: str) -> dict:
    """'54 %' -> {num: 54, prefix: '', suffix: '%'} so the page can count up; anything else stays text."""
    m = re.fullmatch(r"([+−-]?)(\d+(?:[.,]\d+)?)\s*%", (text or "").strip())
    if not m:
        return {"text": text}
    return {"num": float(m.group(2).replace(",", ".")), "prefix": m.group(1), "suffix": "%", "decimals": 0}


def fraction(day: dt.date, span: List[dt.date]) -> float:
    total = (span[1] - span[0]).days or 1
    return round(min(1.0, max(0.0, (day - span[0]).days / total)), 4)


def ticks(card: dict, span: List[dt.date]) -> List[dict]:
    lang = card["lang"]
    if card.get("kind") not in ("year", "all"):
        return [{"x": 0.0, "label": WR.fmt_day(span[0], lang)}, {"x": 1.0, "label": WR.fmt_day(span[1], lang)}]
    starts, day = [], WR.add_months(span[0], 1) if span[0].day > 1 else span[0]
    while day <= span[1]:
        starts.append(day)
        day = WR.add_months(day, 1)
    step = max(1, -(-len(starts) // 10))
    out = []
    for i, day in enumerate(starts):
        if i % step:
            continue
        label = WR.month_name(day.month, lang, short=True).rstrip(".")
        if day.month == 1 and len(starts) > 12:
            label = str(day.year)
        out.append({"x": fraction(day, span), "label": label[:1].upper() + label[1:]})
    return out


def big_label(card: dict, t: dict) -> str:
    start, end = A.day(card["start"]), A.day(card["end"])
    kind = card.get("kind")
    if kind == "year":
        return str(end.year)
    if kind == "month":
        name = WR.month_name(end.month, card["lang"], short=True).rstrip(".")
        return f"{name[:1].upper()}{name[1:]} {end.year}"
    if kind == "week":
        return t["big_week"].format(week=card["slug"].split("W")[-1])
    if kind == "all":
        return str(end.year) if start.year == end.year else f"{start.year}–{end.year % 100:02d}"
    return t["big_days"].format(days=card["days"])


def film_data(card: dict, film: str = "story", accent: str = ACCENT) -> dict:
    """What one film (the card or the story) shows, as formatted text and percentages."""
    lang = card["lang"]
    t = WR.TEXT.get(lang, WR.TEXT["en"])
    width, height = SIZES[film]
    d: Dict[str, object] = {
        "film": film, "width": width, "height": height, "lang": lang,
        "accent": accent if HEX.fullmatch(accent or "") else ACCENT,
        "repo": WR.REPO, "file": f"app-store-wrapped-{card['slug']}" + ("-story" if film == "story" else ""),
        "folio": {"left": card["app"], "right": card["kicker"].replace(" · ", " ")},
        "footer": t["footer_abs"] if card["absolute"] else t["footer"],
        "intro": {"top": t["intro_top"], "title": t["intro_title"], "app": card["app"],
                  "dates": WR.date_line(card), "big": big_label(card, t)},
        "outro": {"head": t["outro_head"].split("|"), "ask_label": t["outro_ask_label"], "ask": t["outro_quote"],
                  "name": "app-store-skills", "sub": t["outro_free"]},
        "ui": {"replay": t["ui_replay"], "video": t["ui_video"], "encoding": t["ui_encoding"],
               "png": t["ui_png"] if film == "card" else t["ui_pngs"], "note": t["ui_note"]},
        "headline": None, "growth": None, "sources": None, "retention": None, "card_sources": None, "stats": [],
    }
    h = card.get("headline")
    if h:
        d["headline"] = {"value": counter(h["value"]), "text": h["text"], "label": h.get("label", ""),
                         "name": h.get("name", "")}

    tiles = {tile["key"]: tile for tile in card.get("all_tiles", card.get("tiles", []))}
    if len(card.get("curve", [])) >= 7 and card.get("curve_span"):
        span = [A.day(card["curve_span"][0]), A.day(card["curve_span"][1])]
        growth = {"title": t["story_growth"], "label": card.get("curve_label", ""),
                  "points": [[x, v] for x, v in zip(card["curve_x"], card["curve"])],
                  "ticks": ticks(card, span), "best": None, "stat": None, "total": None}
        best = card.get("best_month")
        if best:
            first = dt.date(best["year"], best["month"], 1)
            name = WR.month_name(best["month"], lang)
            if best["year"] != A.day(card["end"]).year:
                name += f" {best['year']}"
            growth["best"] = {"x0": fraction(max(first, span[0]), span),
                              "x1": fraction(min(WR.month_end(first), span[1]), span),
                              "label": t["best_label"], "name": name[:1].upper() + name[1:],
                              "value": counter(WR.fmt_pct(best["share"] * 100)), "text": t["best_text"]}
        elif "change" in tiles:
            growth["stat"] = {"value": counter(tiles["change"]["value"]), "text": tiles["change"]["label"]}
        if card["absolute"] and card.get("downloads"):
            growth["total"] = {"value": {"num": card["downloads"]["now"], "group": " " if lang == "fr" else ","},
                               "text": t["total"]}
        d["growth"] = growth

    if card.get("sources"):
        window = card.get("sources_window") or [card["start"], card["end"]]
        when = WR.fmt_range(A.day(window[0]), A.day(window[1]), lang)
        d["sources"] = {"title": t["story_sources"], "window": when,
                        "items": [{"label": s["label"], "share": round(s["share"], 4),
                                   "value": counter(WR.fmt_pct(s["share"] * 100))} for s in card["sources"][:5]]}
        d["card_sources"] = {"caption": f"{t['sources']} · {when}",
                             "items": [{"label": t["short_" + s["key"]], "share": round(s["share"], 4),
                                        "text": WR.fmt_pct(s["share"] * 100).replace(" ", " ")}
                                       for s in card["sources"][:5]]}
    back = [tiles[k] for k in ("return1", "return7") if k in tiles]
    if back:
        note = next((n for n in card.get("notes", []) if n.startswith(t["return_note"].split("{")[0])), "")
        d["retention"] = {"title": t["story_return"], "note": note,
                          "items": [{"value": counter(x["value"]), "text": x["label"],
                                     "dots": int(round(counter(x["value"]).get("num", 0)))} for x in back]}
    tight(d)
    for tile in card.get("tiles", []):
        label = tile["label"]
        d["stats"].append({"value": counter(tile["value"]), "label": tight(label[:1].upper() + label[1:])})
    return d


def tight(obj):
    """Keep '69 %' together on one line: a narrow no-break space before every % in the film's text."""
    if isinstance(obj, str):
        return obj.replace(" %", "\u202f%")
    if isinstance(obj, list):
        for i, x in enumerate(obj):
            obj[i] = tight(x)
    elif isinstance(obj, dict):
        for k in obj:
            obj[k] = tight(obj[k])
    return obj


STYLE = """
  :root { color-scheme: light; }
  html, body { margin: 0; background: #e8e8eb; color: #111; font-family: system-ui, -apple-system, sans-serif; }
  main { min-height: 100vh; box-sizing: border-box; padding: 28px 16px 36px; display: flex; flex-direction: column;
         align-items: center; justify-content: center; gap: 18px; }
  .frame { position: relative; height: min(80vh, calc((100vw - 32px) * %(h)s / %(w)s)); aspect-ratio: %(w)s / %(h)s; }
  canvas { width: 100%%; height: 100%%; display: block; cursor: pointer;
           box-shadow: 0 40px 80px -40px rgba(0, 0, 0, .45); }
  .bars { position: absolute; left: 14px; right: 14px; top: 12px; display: flex; gap: 4px; pointer-events: none; }
  .bars span { flex: 1; height: 3px; background: rgba(17, 17, 17, .16); overflow: hidden; }
  .bars i { display: block; height: 100%%; width: 0; background: #111; }
  .actions { display: flex; gap: 22px; flex-wrap: wrap; justify-content: center; }
  button { font: inherit; font-size: 14px; font-weight: 650; background: none; border: 0; padding: 4px 0;
           border-bottom: 2px solid #111; color: #111; cursor: pointer; }
  button:disabled { opacity: .45; cursor: progress; }
  button:focus-visible { outline: 2px solid %(accent)s; outline-offset: 4px; }
  p { margin: 0; font-size: 13px; line-height: 1.5; color: #6e6e73; max-width: 440px; text-align: center; }
"""


def scene_count(data: dict) -> int:
    """How many scenes motion.js plays (and how many PNG it saves): keep in step with its timeline."""
    if data["film"] == "card":
        return 1
    return 2 + bool(data["headline"]) + bool(data["growth"]) + bool(data["sources"] or data["retention"])


def page(card: dict, data: dict) -> str:
    """A page that plays the film and saves it as PNG or MP4 in the browser (Chrome, Edge, Safari)."""
    width, height, n = data["width"], data["height"], scene_count(data)
    title = escape(f"{card['app']} · App Store Wrapped")
    bars = "".join("<span><i></i></span>" for _ in range(n)) if data["film"] == "story" else ""
    script = open(os.path.join(os.path.dirname(__file__), "motion.js"), encoding="utf-8").read()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    ui = data["ui"]
    return f"""<!doctype html>
<html lang="{data['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{STYLE % {"w": width, "h": height, "accent": data["accent"]}}</style>
</head>
<body>
<main>
  <div class="frame"><canvas id="film" width="{width}" height="{height}"></canvas><div class="bars">{bars}</div></div>
  <div class="actions"><button id="replay">{escape(ui['replay'])}</button>
    <button id="video">{escape(ui['video'])}</button>
    <button id="png">{escape(ui['png'].format(n=n))}</button></div>
  <p>{escape(ui['note'])}</p>
</main>
<script type="application/json" id="wrapped-data">{blob}</script>
<script>{script}</script>
</body>
</html>
"""


def _data_url(value: str) -> bytes:
    return base64.b64decode(value.split(",", 1)[1])


def export(jobs: List[dict], video: bool = True, browser_path: Optional[str] = None) -> Dict[str, object]:
    """Open each page in a headless browser and save its frames (PNG) and its video (MP4).

    jobs: [{"html": path, "pngs": [paths, one per scene], "mp4": path}]. Returns {"error": str|None} and fills
    each job with "made_pngs" and "made_mp4".
    """
    path = browser_path or B.find_browser()
    if not path:
        return {"error": "no Chromium browser found (Chrome, Edge, Brave or Chromium)"}
    try:
        with B.Browser(path) as browser:
            for job in jobs:
                browser.open("file://" + os.path.abspath(job["html"]))
                browser.wait_for("!!(window.wrapped && window.wrapped.ready)")
                job["made_pngs"] = []
                for i, url in enumerate(browser.evaluate("wrapped.posters()") or []):
                    target = job["pngs"][i] if i < len(job["pngs"]) else job["pngs"][-1][:-4] + f"-{i + 1}.png"
                    with open(target, "wb") as f:
                        f.write(_data_url(url))
                    if WR.png_size(target) == (job["size"][0], job["size"][1]):
                        job["made_pngs"].append(target)
                job["made_mp4"] = None
                if video and job.get("mp4"):
                    raw = base64.b64decode(browser.evaluate("wrapped.video()", timeout=900) or "")
                    if raw[4:8] == b"ftyp":
                        with open(job["mp4"], "wb") as f:
                            f.write(raw)
                        job["made_mp4"] = job["mp4"]
    except B.BrowserError as exc:
        return {"error": str(exc)}
    return {"error": None}
