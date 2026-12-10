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


FACTS = ("takeoff", "peak", "world", "rating", "day_one", "rank", "persona")

# The story's timeline. Durations are whole bars of a 120 BPM grid (a beat is 0.5 s, a bar 2 s): every cut and
# every reveal lands on a downbeat of the music. PLAY is the order on screen; KEEP is the order in which scenes get
# a place while the film stays within BUDGET seconds. motion.js plays exactly the list film_data() puts in "scenes".
BEAT, BAR = 0.5, 2.0
SCENE_SECONDS = {"open": 4.0, "takeoff": 6.0, "month": 6.0, "peak": 4.0, "headline": 6.0, "world": 4.0,
                 "rank": 4.0, "rating": 4.0, "day_one": 4.0, "persona": 6.0, "finale": 8.0, "card": 6.0}
# how much slower than drawn every animation of a film plays (1: the scenes are drawn at the speed they play)
PACE = {"story": 1.0, "card": 1.0}
# The year's shape first (a takeoff, else the best month), its biggest day, who sent the users, where they are,
# what they say, how long they stay, where they find it, and who the app is. "month" plays only without a takeoff.
PLAY = ("open", "takeoff", "month", "peak", "headline", "world", "rating", "day_one", "rank", "persona", "finale")
KEEP = ("headline", "takeoff", "month", "persona", "peak", "world", "rating", "day_one", "rank")
BUDGET = 50.0
SOURCE_HEADLINES = ("referrer", "search")     # the headline kinds that are a share of the sources
PERSONAS = ("rocket", "ai_pick", "globetrotter", "magnet", "showcase", "word_of_mouth", "local_hero", "search",
            "steady", "newcomer")
# Words only the film says. Every scene's label, question and line; the numbers come from the facts.
WORDS = {
    "en": {"hook": "recommends {app}.", "by": "App Store review",
           "wrapped": "App Store Wrapped", "question": "Which app sent|you the most users?",
           "change_q": "And compared|with before?", "ref_pill": "Your #1 referring app", "ref_tile": "#1 referring app",
           "peak_pill": "Your biggest day", "avg_day": "an average day", "legend": "= 1 average day",
           "world_pill": "Your top countries", "rest": "Everywhere else", "rating_pill": "Your average rating",
           "review_pill": "A five-star review", "colon": ": ", "quotes": ["“", "”"],
           "out_of": "out of 5.", "love": "They love it.", "like": "They like it a lot.", "fine": "They like it.",
           "rank_pill": "Your best search rank", "rank_line": "in App Store search, {country}",
           "persona_q": "Your app's|personality is…", "also": "Also", "month_q": "Your year,|month by month.",
           "tile_month": "in {month}", "tile_peak": "peak, {date}", "tile_rating": "rating",
           "tile_search": "from App Store search", "tile_countries": "Where they are", "make": "Make yours:",
           "articles": "The"},
    "fr": {"hook": "recommande {app}.", "by": "Avis sur l'App Store",
           "wrapped": "App Store Wrapped", "question": "Quelle app vous a|envoyé le plus de monde ?",
           "change_q": "Et par rapport|à avant ?", "ref_pill": "Votre app n°1 d'origine", "ref_tile": "App n°1 d'origine",
           "peak_pill": "Votre plus gros jour", "avg_day": "un jour moyen", "legend": "= 1 jour moyen",
           "world_pill": "Vos pays en tête", "rest": "Partout ailleurs", "rating_pill": "Votre note moyenne",
           "review_pill": "Un avis cinq étoiles", "colon": "\u00a0: ", "quotes": ["«\u00a0", "\u00a0»"],
           "out_of": "sur 5.", "love": "Ils adorent.", "like": "Ils l'aiment beaucoup.", "fine": "Ils l'aiment bien.",
           "rank_pill": "Votre meilleur classement", "rank_line": "dans la recherche App Store, {country}",
           "persona_q": "La personnalité|de votre app…", "also": "Aussi", "month_q": "Votre année,|mois par mois.",
           "tile_month": "en {month}", "tile_peak": "pic, le {date}", "tile_rating": "note",
           "tile_search": "via la recherche App Store", "tile_countries": "Où ils sont", "make": "Faites le vôtre :",
           "articles": "Le|La|Les|L'"},
}


def fact_counter(text: str) -> dict:
    """Like counter(), for the story's facts: '21 %', '17 min', '45 s' or '#3' count up; anything else is text."""
    m = re.fullmatch(r"(\d+)\s*(min|s)", (text or "").strip())
    if m:
        return {"num": float(m.group(1)), "prefix": "", "suffix": "\u202f" + m.group(2), "decimals": 0}
    m = re.fullmatch(r"#(\d+)", (text or "").strip())
    if m:
        return {"num": float(m.group(1)), "prefix": "#", "suffix": "", "decimals": 0}
    m = re.fullmatch(r"(\d+)\s*×", (text or "").strip())
    if m:
        return {"num": float(m.group(1)), "prefix": "", "suffix": "×", "decimals": 0}
    m = re.fullmatch(r"(\d+)([.,])(\d)", (text or "").strip())     # a rating: 4.9, or 4,9 in French
    if m:
        return {"num": float(m.group(1) + "." + m.group(3)), "prefix": "", "suffix": "", "decimals": 1,
                "point": m.group(2)}
    return counter(text)


def icon_data_url(path: Optional[str], limit: int = 5_000_000) -> Optional[str]:
    """The app icon (or a screenshot) as a data: URL the canvas can draw (a PNG or JPEG of at most `limit` bytes),
    else None."""
    if not path or not os.path.isfile(path) or os.path.getsize(path) > limit:
        return None
    with open(path, "rb") as f:
        raw = f.read()
    if raw[:8] == b"\x89PNG\r\n\x1a\n":
        kind = "png"
    elif raw[:3] == b"\xff\xd8\xff":
        kind = "jpeg"
    else:
        return None
    return f"data:image/{kind};base64," + base64.b64encode(raw).decode("ascii")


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


def timeline(have: Dict[str, bool]) -> List[dict]:
    """The story's scenes, in the order they play, with their durations: the scenes that have data, most
    interesting first, as long as the whole film fits in BUDGET seconds."""
    seconds = SCENE_SECONDS
    names, total = ["open", "finale"], seconds["open"] + seconds["finale"]
    for name in KEEP:
        if have.get(name) and total + seconds[name] <= BUDGET:
            names.append(name)
            total += seconds[name]
    return [{"name": n, "dur": seconds[n]} for n in PLAY if n in names]


def coarse(share: float) -> float:
    """A share as the page draws it: two decimals. Finer ones are in no picture, and the smallest of them would
    let anyone reading the page's source work back to the download counts (one download in a month is a share)."""
    return round(share, 2)


def film_data(card: dict, film: str = "story", accent: str = ACCENT) -> dict:
    """What one film (the card or the story) shows, as formatted text and percentages."""
    lang = card["lang"]
    t = WR.TEXT.get(lang, WR.TEXT["en"])
    width, height = SIZES[film]
    d: Dict[str, object] = {
        "film": film, "width": width, "height": height, "lang": lang,
        "accent": accent if HEX.fullmatch(accent or "") else ACCENT,
        # the icon's own colours make the palette, unless the user chose an accent
        "accent_set": bool(HEX.fullmatch(accent or "")) and accent.upper() != ACCENT.upper(),
        "repo": WR.REPO, "file": f"app-store-wrapped-{card['slug']}" + ("-story" if film == "story" else ""),
        "folio": {"left": card["app"], "right": WORDS.get(lang, WORDS["en"])["wrapped"] + " " + big_label(card, t)},
        "footer": t["footer_abs"] if card["absolute"] else t["footer"],
        "intro": {"top": t["intro_top"], "title": t["intro_title"], "app": card["app"],
                  "dates": WR.date_line(card), "big": big_label(card, t)},
        "outro": {"head": t["outro_head"].split("|"), "ask_label": t["outro_ask_label"], "ask": t["outro_quote"],
                  "name": "app-store-wrapped", "sub": t["outro_free"]},
        "ui": {"replay": t["ui_replay"], "video": t["ui_video"], "encoding": t["ui_encoding"],
               "png": t["ui_image"], "note": t["ui_note"], "start": t["ui_start"], "sound_on": t["ui_sound_on"],
               "sound_off": t["ui_sound_off"], "silent": t["ui_silent"], "prev": t["ui_prev"], "next": t["ui_next"],
               "play": t["ui_play"], "pause": t["ui_pause"], "paused": t["ui_paused"], "mute": t["ui_mute"],
               "unmute": t["ui_unmute"], "share": t["ui_share"], "colour": t["ui_colour"],
               "share_text": t["ui_share_text"], "final": " ".join(t["cover_title"].format(big=big_label(card, t))
                                                                  .split("|"))},
        "cover": {"kicker": t["cover_kicker"].format(app=card["app"]),
                  "title": t["cover_title"].format(big=big_label(card, t)).split("|"),
                  "lede": t["cover_lede"], "go": t["cover_go"]},
        "headline": None, "growth": None, "sources": None, "retention": None, "card_sources": None, "stats": [],
        "icon": icon_data_url(card.get("icon")),
        # the App Store screenshots saved by fetch (none: the story deals colour cards instead)
        "shots": [u for u in (icon_data_url(x, 1_500_000) for x in (card.get("shots") or [])[:3]) if u]
        if film == "story" else [],
        "words": dict(WORDS.get(lang, WORDS["en"])),
        "months": None,
    }
    h = card.get("headline")
    if h:
        d["headline"] = {"value": counter(h["value"]), "text": h["text"], "label": h.get("label", ""),
                         "name": h.get("name", ""), "tease": "", "window": "", "hook": ""}
        if h.get("kind") == "referrer" and h.get("name"):     # the scene opens on the app that sends the users
            d["headline"]["hook"] = WORDS.get(lang, WORDS["en"])["hook"].format(app=card["app"])

    tiles = {tile["key"]: tile for tile in card.get("all_tiles", card.get("tiles", []))}
    if len(card.get("curve", [])) >= 7 and card.get("curve_span"):
        span = [A.day(card["curve_span"][0]), A.day(card["curve_span"][1])]
        growth = {"title": t["story_growth"], "label": card.get("curve_label", ""),
                  "points": [[x, round(v)] for x, v in zip(card["curve_x"], card["curve"])],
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
                        "items": [{"label": s["label"], "share": coarse(s["share"]),
                                   "value": counter(WR.fmt_pct(s["share"] * 100))} for s in card["sources"][:5]]}
        d["card_sources"] = {"caption": f"{t['sources']} · {when}",
                             "items": [{"label": t["short_" + s["key"]], "share": coarse(s["share"]),
                                        "text": WR.fmt_pct(s["share"] * 100).replace(" ", " ")}
                                       for s in card["sources"][:5]]}
        if d["headline"] and (h or {}).get("kind") in SOURCE_HEADLINES:   # a share of the sources: say when
            d["headline"].update({"tease": t["story_sources"], "window": when})
    back = [tiles[k] for k in ("return1", "return7") if k in tiles]
    if back:
        note = next((n for n in card.get("notes", []) if n.startswith(t["return_note"].split("{")[0])), "")
        d["retention"] = {"title": t["story_return"], "note": note,
                          "items": [{"value": counter(x["value"]), "text": x["label"],
                                     "dots": int(round(counter(x["value"]).get("num", 0)))} for x in back]}
    facts = card.get("facts") or {}
    d["facts"] = [{"key": k, "label": facts[k]["label"], "value": fact_counter(facts[k].get("value", "")),
                   "text": facts[k].get("text", "")} for k in FACTS if k in facts
                  # one country is no ranking: its share is in the persona and on the share card (the public demo
                  # leaves the count out, so the countries listed count too)
                  and not (k == "world" and max(facts[k].get("count") or 0,
                                                len([c for c in facts[k]["top"] if c["share"] > 0])) < 2)]
    for fact in d["facts"]:
        src = facts[fact["key"]]
        if fact["key"] == "rank":                   # the search term is typed before the position shows
            fact.update({"term": src.get("term", ""), "country": src.get("country", "")})
        elif fact["key"] == "takeoff":              # bands per month, the quiet ones, then the best one
            fact.update({"head": src["head"], "month": src["month"], "quiet": src["quiet"],
                         "months": [dict(m, share=coarse(m["share"])) for m in src["months"]],
                         "then": src.get("then", ""), "before": counter(src.get("before", ""))})
        elif fact["key"] == "peak":
            fact.update({"name": src["name"], "date": src["date"]})
        elif fact["key"] == "world":                # country codes: the page names them in its language
            rest = rest_share(src["top"])
            fact.update({"count": src["count"], "top": [{"code": c["code"], "share": coarse(c["share"]),
                                                          "value": counter(c["value"])} for c in src["top"]],
                         "rest": coarse(rest), "rest_value": counter(WR.fmt_pct(rest * 100))})
        elif fact["key"] == "rating":
            fact.update({"stars": round(src.get("stars", 0), 2), "quote": src.get("quote"),
                         "by": WORDS.get(lang, WORDS["en"])["by"]})
        elif fact["key"] == "persona":              # the slot reel spins through every personality first
            fact.update({"key": "persona", "name": src["name"], "why": src["why"], "also": src["also"],
                         "trait": src["key"], "country": src.get("country", ""),
                         "reel": [t["persona_" + k] for k in PERSONAS]})
    best = card.get("best_month")
    if card.get("months") and best:                 # the best-month scene: every month as a band
        name = WR.month_name(best["month"], lang)
        d["months"] = {"items": [{"label": m["label"], "name": m["name"], "share": coarse(m["share"]),
                                  "best": (m.get("year"), m.get("month")) == (best["year"], best["month"])}
                                 for m in card["months"]],
                       "month": name, "value": counter(WR.fmt_pct(best["share"] * 100)), "text": t["best_text"],
                       "label": t["best_label"]}
    growth = d["growth"]
    have = {"headline": bool(d["headline"]), "return": bool(d["retention"]),
            # a curve alone says nothing: it plays with the best month, or with a change the headline did not use
            "month": bool(growth and (growth["best"] or (growth["stat"] and (h or {}).get("kind") != "change")))}
    have.update({fact["key"]: True for fact in d["facts"]})
    if have.get("takeoff"):
        have["month"] = False
    d["poster"] = poster(card, d, t)
    d["scenes"] = timeline(have) if film == "story" else [{"name": "card", "dur": SCENE_SECONDS["card"]}]
    d["pace"] = PACE[film]
    tight(d)
    for tile in card.get("tiles", []):
        label = tile["label"]
        d["stats"].append({"value": counter(tile["value"]), "label": tight(label[:1].upper() + label[1:])})
    return d


def poster(card: dict, d: dict, t: dict) -> dict:
    """The share card at the end: a title, the app's personality, two short lists (countries, sources) and up to
    four numbers, the strongest first."""
    facts = card.get("facts") or {}
    out = {"title": t["poster_title"].format(app=card["app"], big=big_label(card, t)), "persona": None,
           "countries": None, "sources": None, "stats": [], "make": t["poster_make"]}
    if "persona" in facts:
        out["persona"] = {"label": facts["persona"]["label"], "name": facts["persona"]["name"],
                          "why": facts["persona"]["why"], "country": facts["persona"].get("country", "")}
    if "world" in facts:
        out["countries"] = {"label": t["poster_countries"], "codes": [c["code"] for c in facts["world"]["top"]]}
    if card.get("sources"):
        head = card.get("headline") or {}
        named = head.get("name") if head.get("kind") == "referrer" else ""
        out["sources"] = {"label": t["poster_sources"],
                          "items": [t["short_" + s["key"]] + (f" ({named})" if named and s["key"] == "referrer" else "")
                                    for s in sorted(card["sources"], key=lambda s: -s["share"])
                                    if s["key"] != "other"][:3]}
    stats = out["stats"]
    if "takeoff" in facts:
        stats.append((facts["takeoff"]["value"], t["poster_month"].format(month=facts["takeoff"]["month"])))
    elif card.get("best_month"):
        b = card["best_month"]
        stats.append((WR.fmt_pct(b["share"] * 100), t["poster_month"].format(month=WR.month_name(b["month"],
                                                                                               card["lang"]))))
    head = card.get("headline") or {}
    if head.get("kind") == "referrer":
        stats.append((head["value"], t["poster_referrer"]))
    if "day_one" in facts:
        stats.append((facts["day_one"]["value"], t["poster_day_one"]))
    if facts.get("rating", {}).get("value"):
        stats.append((facts["rating"]["value"], t["poster_rating"]))
    if "rank" in facts:
        stats.append((facts["rank"]["value"], t["poster_rank"].format(country=facts["rank"]["country"])))
    if "peak" in facts:
        stats.append((facts["peak"]["value"], t["poster_peak"].format(date=facts["peak"]["name"])))
    out["stats"] = [{"value": fact_counter(v), "text": x, "star": v == facts.get("rating", {}).get("value")}
                    for v, x in stats[:4]]
    out["tiles"], out["rows"] = pack(card_tiles(card, t))
    return out


def rest_share(top: List[dict]) -> float:
    """What the top countries leave to every other country."""
    return max(0.0, 1.0 - sum(c["share"] for c in top))


def card_tiles(card: dict, t: dict) -> List[dict]:
    """The share card's tiles, the strongest first: app icons with one number (span 1) and widgets (span 2)."""
    lang = card["lang"]
    w = WORDS.get(lang, WORDS["en"])
    facts = card.get("facts") or {}
    head = card.get("headline") or {}
    out: List[dict] = []
    if head.get("kind") == "referrer" and head.get("name"):
        out.append({"kind": "ref", "span": 2, "head": w["ref_tile"], "name": head["name"],
                    "value": counter(head["value"]), "text": t["poster_referrer"], "label": t["poster_sources"]})
    elif head.get("kind") in ("search", "change"):
        label = w["tile_search"] if head["kind"] == "search" else next(
            (x["label"] for x in card.get("all_tiles", []) if x["key"] == "change"), "")
        out.append({"kind": "stat", "span": 1, "value": counter(head["value"]), "label": label})
    if card["absolute"] and (card.get("downloads") or {}).get("now"):
        out.append({"kind": "total", "span": 2, "value": {"text": WR.fmt_int(card["downloads"]["now"], lang)},
                    "label": t["total"]})
    if "takeoff" in facts:
        out.append({"kind": "stat", "span": 1, "value": counter(facts["takeoff"]["value"]),
                    "label": w["tile_month"].format(month=facts["takeoff"]["month"])})
    elif card.get("best_month"):
        b = card["best_month"]
        out.append({"kind": "stat", "span": 1, "value": counter(WR.fmt_pct(b["share"] * 100)),
                    "label": w["tile_month"].format(month=WR.month_name(b["month"], lang))})
    if "peak" in facts:
        out.append({"kind": "stat", "span": 1, "value": fact_counter(facts["peak"]["value"]),
                    "label": w["tile_peak"].format(date=facts["peak"]["name"])})
    if facts.get("rating", {}).get("value"):
        out.append({"kind": "stat", "span": 1, "value": fact_counter(facts["rating"]["value"]), "star": True,
                    "label": w["tile_rating"]})
    if "day_one" in facts:
        out.append({"kind": "stat", "span": 1, "value": fact_counter(facts["day_one"]["value"]),
                    "label": t["poster_day_one"]})
    if "rank" in facts:
        out.append({"kind": "stat", "span": 1, "value": fact_counter(facts["rank"]["value"]),
                    "sub": ("« {} »" if lang == "fr" else "“{}”").format(facts["rank"]["term"]),
                    "label": t["poster_rank"].format(country=facts["rank"]["country"])})
    if "world" in facts:
        out.append({"kind": "bars", "span": 2, "head": t["poster_countries"], "label": w["tile_countries"],
                    "items": [{"code": c["code"], "share": coarse(c["share"]),
                               "text": WR.fmt_pct(c["share"] * 100)} for c in facts["world"]["top"]]})
    if card.get("sources") and head.get("kind") != "referrer":
        top = sorted(card["sources"], key=lambda s: -s["share"])[:3]
        out.append({"kind": "bars", "span": 2, "head": t["poster_sources"], "label": t["sources"],
                    "items": [{"label": t["short_" + s["key"]], "share": coarse(s["share"]),
                               "text": WR.fmt_pct(s["share"] * 100)} for s in top]})
    for x in card.get("all_tiles", []):              # the card's own numbers, when the story did not tell them
        if (x["key"] in ("return1", "return7") or (x["key"] == "change" and head.get("kind") != "change")
                or (x["key"] == "countries" and "world" not in facts)):
            out.append({"kind": "stat", "span": 1, "value": counter(x["value"]), "label": x["label"]})
    return out


def pack(tiles: List[dict], cols: int = 3, rows: int = 3):
    """Place the tiles on a grid of `rows` rows of `cols` units, in order of interest: each takes the first row
    with room for it (so a small tile fills a gap a wide one left), and what does not fit is left out.
    Returns (the tiles placed, each with its "row" and "col"; the units used in each row)."""
    used: List[int] = []
    placed: List[dict] = []
    for tile in tiles:
        row = next((r for r, n in enumerate(used) if n + tile["span"] <= cols), None)
        if row is None:
            if len(used) == rows or tile["span"] > cols:
                continue
            used.append(0)
            row = len(used) - 1
        placed.append(dict(tile, row=row, col=used[row]))
        used[row] += tile["span"]
    placed.sort(key=lambda x: (x["row"], x["col"]))
    return placed, used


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
  :root { color-scheme: dark; --paper: #fbf3ea; --ink: #15130f; --a: #ff4b1f; --b: #1fd3b0; --c: #2d5bff;
          --y: #ffe066; --on-c: #fbf3ea; --on-a: #15130f; --on-y: #15130f; }
  html, body { height: 100%%; margin: 0; overflow: hidden; background: #0e0e10; color: var(--paper);
               font-family: system-ui, -apple-system, "Helvetica Neue", sans-serif; }
  body { display: flex; flex-direction: column; align-items: center; justify-content: center; }
  .frame { position: relative; flex: none; aspect-ratio: %(w)s / %(h)s; cursor: pointer; container-type: size;
           height: min(94vh, calc(100vw * %(h)s / %(w)s)); height: min(94dvh, calc(100vw * %(h)s / %(w)s));
           touch-action: manipulation; user-select: none; -webkit-user-select: none; -webkit-touch-callout: none;
           -webkit-tap-highlight-color: transparent; border-radius: clamp(14px, 2.2vh, 28px); overflow: hidden;
           box-shadow: 0 0 0 3px var(--ink), 0 30px 90px rgba(0, 0, 0, .55); }
  canvas { width: 100%%; height: 100%%; display: block; }
  /* the controls: stickers, as the story draws them. Ink outline, hard ink shadow, heavy type */
  button { font: inherit; color: inherit; cursor: pointer; }
  button:focus-visible { outline: 4px solid var(--y); outline-offset: 3px; }
  .sticker, .round, .go, .actions button, .swatches button {
    border: 3px solid var(--ink); box-shadow: 0 5px 0 var(--ink); transition: transform .12s ease, box-shadow .12s ease; }
  .round:active, .go:active, .actions button:active, .swatches button:active {
    transform: translateY(4px); box-shadow: 0 1px 0 var(--ink); }
  .bars { position: absolute; left: 3%%; right: 3%%; top: 1.2%%; display: flex; gap: 5px; pointer-events: none;
          z-index: 3; }
  .bars span { flex: 1; height: 7px; border-radius: 4px; background: rgba(21, 19, 15, .28); overflow: hidden;
               box-shadow: 0 0 0 1.5px rgba(251, 243, 234, .55); }
  .bars i { display: block; height: 100%%; width: 0; background: var(--paper); border-radius: 4px; }
  .glow { position: fixed; left: 50%%; top: 50%%; width: 120vmax; height: 120vmax; border-radius: 50%%;
          transform: translate(-50%%, -50%%); background: #222; opacity: .38; filter: blur(140px);
          transition: background-color .5s ease; pointer-events: none; }
  .stage { position: relative; display: flex; align-items: center; justify-content: center; gap: 28px;
           max-width: 100vw; }
  .round { width: 54px; height: 54px; padding: 0; border-radius: 50%%; display: grid; place-items: center;
           background: var(--paper); color: var(--ink); }
  .round svg { width: 24px; height: 24px; display: block; }
  .nav { width: 76px; height: 76px; flex: none; background: var(--y); color: var(--ink); }
  .nav:hover { transform: rotate(-6deg) scale(1.05); }
  .nav svg { width: 32px; height: 32px; }
  .tools { position: absolute; right: 3.4%%; top: 4.2%%; display: flex; gap: 12px; z-index: 3; }
  .round .i-play, .round .i-off { display: none; }
  body.paused .round .i-play, body.ended .round .i-play { display: block; }
  body.paused .round .i-pause, body.ended .round .i-pause { display: none; }
  body.muted .round .i-off { display: block; }
  body.muted .round .i-on { display: none; }
  .pill { position: absolute; left: 50%%; top: 50%%; z-index: 3; transform: translate(-50%%, -50%%) rotate(-4deg) scale(.6);
          opacity: 0; padding: 16px 30px; border-radius: 999px; background: var(--y); color: var(--ink);
          border: 3px solid var(--ink); box-shadow: 0 6px 0 var(--ink); font-size: 22px; font-weight: 900;
          letter-spacing: .08em; text-transform: uppercase; transition: opacity .15s ease, transform .2s cubic-bezier(.3,1.6,.5,1);
          pointer-events: none; }
  body.paused .pill { opacity: 1; transform: translate(-50%%, -50%%) rotate(-4deg) scale(1); }
  body:not(.started) .tools, body:not(.started) .bars { visibility: hidden; }
  body.card .nav, body.card .bars { display: none; }
  @media (max-width: 760px), (pointer: coarse) {
    .nav { display: none; }
    .frame { border-radius: 0; box-shadow: none; }
  }
  /* the cover, before the first tap (the tap lets the music start): the app's colours, its icon slapped on a band,
     big type from the bottom up, the button last. A column, so nothing overlaps whatever the language */
  .start { position: absolute; inset: 0; z-index: 4; overflow: hidden; background: var(--c); color: var(--on-c);
           display: flex; flex-direction: column; padding: 7cqh 7cqw 7cqh; box-sizing: border-box;
           pointer-events: none; transition: opacity .3s ease, visibility 0s linear .3s; }
  body.started .start { opacity: 0; visibility: hidden; }
  .start .band { position: absolute; left: -20cqw; right: -20cqw; top: 17cqh; height: 12cqh; background: var(--a);
                 transform: rotate(-8deg); box-shadow: 0 0 0 1.2cqw var(--ink); }
  .start .icon { position: absolute; width: 34cqw; height: 34cqw; right: 8cqw; top: 8cqh; border-radius: 22.5%%;
                 transform: rotate(8deg); object-fit: cover; border: 1.3cqw solid var(--paper);
                 box-shadow: 1.6cqw 2.2cqw 0 var(--ink); background: var(--ink); }
  .start .icon[hidden] { display: none; }
  .start .text { position: relative; flex: 1; display: flex; flex-direction: column; justify-content: flex-end; }
  .start .kicker { align-self: flex-start; margin: 0 0 auto; padding: 1.6cqw 3.2cqw; border-radius: 999px;
                   background: var(--ink); color: var(--paper); font-size: 3.3cqw; font-weight: 850;
                   letter-spacing: .06em; text-transform: uppercase; }
  .start h1 { margin: 4cqh 0 0; font-size: min(17cqw, 9.6cqh); font-weight: 900; font-stretch: ultra-condensed;
              line-height: .88; letter-spacing: -.01em; text-transform: uppercase; overflow-wrap: anywhere; }
  .start h1 span { display: block; }
  .start h1 span:nth-child(2) { color: var(--y); -webkit-text-stroke: .5cqw var(--ink); paint-order: stroke fill; }
  .start .lede { margin: 3cqh 0 0; max-width: 80cqw; font-size: min(4.4cqw, 2.5cqh); font-weight: 750;
                 line-height: 1.25; }
  .start .bottom { position: relative; margin-top: 4cqh; }
  .start .go { pointer-events: auto; display: inline-flex; align-items: center; gap: 3cqw; border-width: .7cqw;
               box-shadow: 0 1.4cqw 0 var(--ink); padding: 3.8cqw 8cqw 3.8cqw 6cqw; border-radius: 999px;
               background: var(--y); color: var(--ink); font-size: 7cqw; font-weight: 900; font-stretch: condensed;
               letter-spacing: .01em; text-transform: uppercase; transform: rotate(-3deg); }
  .start .go:hover { transform: rotate(-3deg) scale(1.04); }
  .start .go svg { width: 6cqw; height: 6cqw; }
  body.loading .start .go { opacity: .6; animation: wait 1s ease-in-out infinite alternate; }
  @keyframes wait { to { opacity: .95; } }
  /* the share slide, one more segment after the last scene: the poster to save as an image or a video, in the
     colour the person picks, and the buttons. The bars and the round controls stay */
  .final { position: absolute; inset: 0; z-index: 2; display: flex; flex-direction: column; align-items: center;
           justify-content: space-between; padding: max(12.5cqh, 84px) 6cqw 2.4cqh; box-sizing: border-box; cursor: default;
           background: var(--ink); color: var(--paper); opacity: 0; visibility: hidden;
           transition: opacity .3s ease, visibility 0s linear .3s; }
  body.ended .final { opacity: 1; visibility: visible; transition: opacity .3s ease, visibility 0s; }
  .final .folio { position: absolute; left: 6.5cqw; top: calc(4.2%% + 27px); transform: translateY(-50%%); display: flex;
                  align-items: center; gap: 1.8cqw; font-size: 3.2cqw; font-weight: 900; white-space: nowrap;
                  max-width: calc(93.5cqw - 140px); overflow: hidden; }
  .final .folio div { display: flex; flex-direction: column; min-width: 0; gap: .4cqw; line-height: 1.05; }
  .final .folio b, .final .folio span { overflow: hidden; text-overflow: ellipsis; }
  .final .folio img { width: 6cqw; height: 6cqw; border-radius: 22.5%%; }
  .final .folio img[hidden] { display: none; }
  .final .folio span { opacity: .7; font-size: 2.4cqw; font-weight: 750; letter-spacing: .06em; text-transform: uppercase; }
  .final .kicker { margin: 0; font-size: 6.4cqw; font-weight: 900; font-stretch: ultra-condensed; line-height: 1;
                   text-align: center; text-transform: uppercase; }
  .final .poster { position: relative; flex: none; height: 54cqh; aspect-ratio: %(w)s / %(h)s; }
  body.card .final .poster { height: 46cqh; }
  .final canvas { border-radius: 2cqw; box-shadow: 0 0 0 .7cqw var(--paper), 1.6cqw 2cqw 0 .7cqw var(--a);
                  transform: rotate(-2deg); }
  .swatches { position: absolute; left: calc(100%% + 3.6cqw); top: 0; display: flex; flex-direction: column;
              gap: 2.6cqw; }
  .swatches button { width: 8.6cqw; height: 8.6cqw; padding: 0; border-radius: 2.2cqw; border-color: var(--paper);
                     box-shadow: 0 .9cqw 0 var(--paper); }
  .swatches button[aria-pressed="true"] { transform: rotate(-10deg) scale(1.12); outline: .7cqw solid var(--y);
                                          outline-offset: .5cqw; }
  .actions { display: grid; grid-template-columns: 1fr 1fr; gap: 3cqw 2.6cqw; width: 100%%; }
  .actions button { border-radius: 999px; padding: 2.8cqw 1cqw; font-size: 4.2cqw; font-weight: 900;
                    letter-spacing: -.01em; white-space: nowrap; color: var(--ink); background: var(--paper);
                    border-color: var(--paper); box-shadow: 0 1.1cqw 0 rgba(251, 243, 234, .45); }
  .actions .solid { background: var(--y); border-color: var(--y); }
  .actions #video { background: var(--a); border-color: var(--a); color: var(--on-a); }
  .actions button:hover { transform: translateY(-2px) rotate(-1deg); }
  .actions button:disabled { opacity: .6; cursor: progress; }
  .actions button[hidden] { display: none; }
  .actions button[hidden] + button { grid-column: span 2; }
  .final .status { margin: 0; min-height: 1.4em; font-size: 2.8cqw; font-weight: 700; opacity: .8;
                   text-align: center; }
"""


def _icon(body: str, cls: str = "", line: bool = False) -> str:
    paint = 'fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"' \
        if line else 'fill="currentColor"'
    return f'<svg class="{cls}" viewBox="0 0 24 24" aria-hidden="true" {paint}>{body}</svg>'


SPEAKER = '<path d="M3.5 9.2h3.6L12 5.3v13.4l-4.9-3.9H3.5z"/>'
ICONS = {
    "prev": _icon('<path d="M14.5 5.5 8 12l6.5 6.5"/>', line=True),
    "next": _icon('<path d="M9.5 5.5 16 12l-6.5 6.5"/>', line=True),
    "pause": _icon('<rect x="6.5" y="5" width="3.8" height="14" rx="1"/><rect x="13.7" y="5" width="3.8" height="14" '
                   'rx="1"/>', "i-pause"),
    "play": _icon('<path d="M8 5.2v13.6c0 .6.7 1 1.2.7l10.3-6.8c.5-.3.5-1 0-1.3L9.2 4.6c-.5-.4-1.2 0-1.2.6z"/>',
                  "i-play"),
    "on": _icon(SPEAKER + '<path d="M15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11" fill="none" '
                'stroke="currentColor" stroke-width="2" stroke-linecap="round"/>', "i-on"),
    "off": _icon(SPEAKER + '<path d="m16 9.5 5 5m0-5-5 5" fill="none" stroke="currentColor" stroke-width="2" '
                 'stroke-linecap="round"/>', "i-off"),
}


def scene_count(data: dict) -> int:
    """How many scenes motion.js plays (and how many PNG it saves): it plays the list made by timeline()."""
    return len(data["scenes"])


def page(card: dict, data: dict) -> str:
    """The story page: it fills the window and plays on a tap (the tap lets the music start); tap the right or
    left side to move, hold to pause. After the last scene, one more segment (the share slide) shows the poster
    and offers to save the PNG or the MP4, to share, or to replay. The same page is what export() records. One file, no
    server, nothing loaded from the network."""
    width, height, n = data["width"], data["height"], scene_count(data)
    title = escape(f"{card['app']} · App Store Wrapped")
    # one bar per scene, and a last one for the share slide (the segment after the finale)
    bars = "".join("<span><i></i></span>" for _ in range(n + 1)) if data["film"] == "story" else ""
    with open(os.path.join(os.path.dirname(__file__), "motion.js"), encoding="utf-8") as f:
        script = f.read()
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    ui, cover = data["ui"], data["cover"]
    return f"""<!doctype html>
<html lang="{data['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{STYLE % {"w": width, "h": height, "accent": data["accent"]}}</style>
</head>
<body class="{data['film']}">
<div class="glow" id="glow"></div>
<div class="stage">
<button id="prev" class="round nav" aria-label="{escape(ui['prev'])}" title="{escape(ui['prev'])}">{ICONS['prev']}</button>
<div class="frame" id="frame"><canvas id="film" width="{width}" height="{height}"></canvas><div class="bars">{bars}</div>
  <div class="tools">
    <button id="play" class="round" aria-label="{escape(ui['pause'])}" title="{escape(ui['pause'])}">{ICONS['pause']}{ICONS['play']}</button>
    <button id="mute" class="round" aria-label="{escape(ui['mute'])}" title="{escape(ui['mute'])}">{ICONS['on']}{ICONS['off']}</button>
  </div>
  <div class="pill">{escape(ui['paused'])}</div>
  <div class="start" id="cover"><i class="band"></i><img class="icon" id="cover-icon" alt="" hidden>
    <div class="text"><p class="kicker">{escape(cover['kicker'])}</p>
      <h1>{"".join(f"<span>{escape(line)}</span>" for line in cover['title'])}</h1>
      <p class="lede">{escape(cover['lede'])}</p></div>
    <div class="bottom"><button class="go" id="go">{ICONS['play'].replace('i-play', 'go-icon')}{escape(cover['go'])}</button>
</div></div>
  <div class="final" id="final">
    <div class="folio"><img id="final-icon" alt="" hidden><div><b>{escape(data['folio']['left'])}</b><span>{escape(data['folio']['right'])}</span></div></div>
    <p class="kicker">{escape(ui['final'])}</p>
    <div class="poster"><canvas id="preview" width="{width}" height="{height}"></canvas>
      <div class="swatches" id="swatches" role="group" aria-label="{escape(ui['colour'])}"></div></div>
    <div class="actions"><button class="solid" id="png">{escape(ui['png'])}</button>
      <button id="video">{escape(ui['video'])}</button><button id="share" hidden>{escape(ui['share'])}</button>
      <button id="replay">{escape(ui['replay'])}</button></div>
    <p class="status" id="status"></p></div></div>
<button id="next" class="round nav" aria-label="{escape(ui['next'])}" title="{escape(ui['next'])}">{ICONS['next']}</button>
</div>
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
    each job with "made_pngs", "made_mp4" and "audio" ("aac" when the music is in the MP4, "none" when the
    browser cannot encode AAC and the video is silent).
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
                        job["audio"] = browser.evaluate("wrapped.audio")     # "aac", or "none": a silent video
    except B.BrowserError as exc:
        return {"error": str(exc)}
    return {"error": None}
