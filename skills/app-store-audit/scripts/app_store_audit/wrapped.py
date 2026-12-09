"""A shareable "Wrapped" card (SVG, HTML and PNG 1080x1350) and story (3 to 5 slides, 1080x1920) built from
the local data, for the last N days, a week, a month, a year or everything since launch.

Percentages, indices and shares only by default, so a developer can post it without revealing volumes.
`absolute=True` adds the counts. Every block states its own window when the data behind it is shorter than the
period (Sales reports go back 365 days; Analytics Reports only start on the day they were requested).
The PNG is rendered by a headless Chrome / Chromium / Edge / Brave when one is installed, else by macOS Quick
Look; otherwise the HTML page has a "Save PNG" button.
"""
from __future__ import annotations

import calendar
import datetime as dt
import glob
import os
import shutil
import struct
import subprocess
import tempfile
from collections import Counter
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from . import analysis as A
from .fetch import ensure_dir
from .report import AppData

W, H = 1080, 1350          # card
SW, SH = 1080, 1920        # story slide
REPO = "github.com/nicovlr/app-store-skills"
ACCENT = "#0a66d8"
INK, MUTED, LINE, BG, CARD = "#1d1d1f", "#6e6e73", "#d2d2d7", "#f5f5f7", "#ffffff"
FONT = "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Helvetica Neue', Helvetica, Arial, sans-serif"
PERIODS = ("days", "week", "month", "year", "all")

MONTHS = {
    "en": ("January February March April May June July August September October November December".split(),
           "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()),
    "fr": ("janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(),
           "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()),
}

TEXT = {
    "en": {
        "kicker_days": "APP STORE WRAPPED · LAST {days} DAYS",
        "kicker_week": "APP STORE WRAPPED · WEEK {week}",
        "kicker_month": "APP STORE WRAPPED · {month} {year}",
        "kicker_year": "APP STORE WRAPPED · {year}",
        "kicker_launch": "APP STORE WRAPPED · SINCE LAUNCH",
        "kicker_all": "APP STORE WRAPPED · ALL YOUR DATA",
        "title_days": "Last {days} days", "title_week": "Week {week}", "title_month": "{month} {year}",
        "title_year": "Wrapped {year}", "title_launch": "Since launch", "title_all": "All your data",
        "so_far": "so\u00a0far", "since_launch": "since\u00a0launch", "since": "data since {date}",
        "prev_days": "the {days} days before", "prev_week": "the week before", "prev_month": "{month}",
        "prev_month_partial": "the same days of {month}", "prev_year": "{year}",
        "prev_year_partial": "the same days of {year}",
        "referrer_head": "of new users came from links in other apps.",
        "referrer_sub": "Top referrer named by Apple: {name}.",
        "search_head": "of new users found it by searching the App Store.",
        "growth_head": "first-time downloads vs {prev}.",
        "downloads": "new downloads vs {prev}",
        "total": "first-time downloads",
        "best_month": "best month: {share} of the downloads",
        "return1": "come back the next day",
        "return7": "still open it on day 7",
        "return_note": "Return rates: downloads since {date}, devices that share analytics.",
        "countries": "of downloads from {list}",
        "sources": "Where new users come from",
        "curve_avg": "First-time downloads, 7-day average, {span} (peak = 100)",
        "curve_week": "First-time downloads per week, {span} (peak = 100)",
        "last_n": "last {n} days",
        "footer": "Percentages only · official App Store Connect data",
        "footer_abs": "Official App Store Connect data",
        "made": "Made with app-store-skills · " + REPO,
        "search": "App Store search", "browse": "App Store browse (Today, charts)",
        "referrer": "Links in other apps", "web": "Links on websites", "other": "Other",
        "top": "top: {name}", "new": "new",
        "story_growth": "Downloads over time",
        "story_sources": "Where new users come from",
        "story_return": "Do they come back?",
        "outro_made": "Made with",
        "outro_sub": "Built on a Mac from official App Store Connect data. Nothing was uploaded.",
        "outro_pct": "Percentages only.",
        "outro_ask": "Ask Claude: “make my App Store Wrapped”",
    },
    "fr": {
        "kicker_days": "APP STORE WRAPPED · {days} DERNIERS JOURS",
        "kicker_week": "APP STORE WRAPPED · SEMAINE {week}",
        "kicker_month": "APP STORE WRAPPED · {month} {year}",
        "kicker_year": "APP STORE WRAPPED · {year}",
        "kicker_launch": "APP STORE WRAPPED · DEPUIS LE LANCEMENT",
        "kicker_all": "APP STORE WRAPPED · TOUTES VOS DONNÉES",
        "title_days": "{days} derniers jours", "title_week": "Semaine {week}", "title_month": "{month} {year}",
        "title_year": "Wrapped {year}", "title_launch": "Depuis le lancement", "title_all": "Toutes vos données",
        "so_far": "en\u00a0cours", "since_launch": "depuis le\u00a0lancement", "since": "données depuis le {date}",
        "prev_days": "les {days} j d'avant", "prev_week": "la semaine d'avant", "prev_month": "{month}",
        "prev_month_partial": "les mêmes jours en {month}", "prev_year": "{year}",
        "prev_year_partial": "les mêmes jours en {year}",
        "referrer_head": "des nouveaux utilisateurs viennent d'un lien dans une autre app.",
        "referrer_sub": "Première app nommée par Apple : {name}.",
        "search_head": "des nouveaux utilisateurs l'ont trouvée en cherchant sur l'App Store.",
        "growth_head": "de premiers téléchargements vs {prev}.",
        "downloads": "de téléchargements vs {prev}",
        "total": "premiers téléchargements",
        "best_month": "meilleur mois : {share} des téléchargements",
        "return1": "reviennent le lendemain",
        "return7": "l'ouvrent encore à J7",
        "return_note": "Retour : téléchargements depuis le {date}, appareils qui partagent leurs données.",
        "countries": "des téléchargements : {list}",
        "sources": "D'où viennent les nouveaux utilisateurs",
        "curve_avg": "Premiers téléchargements, moyenne sur 7 jours, {span} (pic = 100)",
        "curve_week": "Premiers téléchargements par semaine, {span} (pic = 100)",
        "last_n": "{n} derniers jours",
        "footer": "Pourcentages seulement · données officielles App Store Connect",
        "footer_abs": "Données officielles App Store Connect",
        "made": "Fait avec app-store-skills · " + REPO,
        "search": "Recherche App Store", "browse": "Navigation App Store (Aujourd'hui, tops)",
        "referrer": "Liens dans d'autres apps", "web": "Liens sur des sites", "other": "Autre",
        "top": "1re : {name}", "new": "nouveau",
        "story_growth": "Les téléchargements dans le temps",
        "story_sources": "D'où viennent les nouveaux utilisateurs",
        "story_return": "Est-ce qu'ils reviennent ?",
        "outro_made": "Fait avec",
        "outro_sub": "Fait sur un Mac à partir des données officielles App Store Connect. Rien n'a été envoyé.",
        "outro_pct": "Pourcentages seulement.",
        "outro_ask": "Demandez à Claude : « fais mon App Store Wrapped »",
    },
}

SOURCE_KEY = {"App Store search": "search", "App Store browse": "browse", "App referrer": "referrer",
              "Web referrer": "web"}


# ---------------------------------------------------------------- small helpers

def trailing_mean(values: List[float], size: int = 7) -> List[float]:
    out = []
    for i in range(len(values)):
        part = values[max(0, i - size + 1):i + 1]
        out.append(sum(part) / len(part))
    return out


def index_to_peak(values: List[float]) -> List[float]:
    peak = max(values) if values else 0
    return [v / peak * 100 if peak else 0 for v in values]


def weekly_sums(values: List[float]) -> List[float]:
    """Sums of 7-day blocks ending on the last value; a shorter first block is dropped (it would look like a dip)."""
    out = []
    i = len(values)
    while i - 7 >= 0:
        out.append(sum(values[i - 7:i]))
        i -= 7
    return out[::-1]


def fmt_pct(value: Optional[float], signed: bool = False) -> str:
    if value is None:
        return "—"
    text = f"{value:+.0f} %" if signed else f"{value:.0f} %"
    return text.replace("-", "−")


def fmt_int(value: int, lang: str) -> str:
    text = f"{value:,}"
    return text.replace(",", " ") if lang == "fr" else text


def month_name(month: int, lang: str, short: bool = False) -> str:
    full, abbr = MONTHS.get(lang, MONTHS["en"])
    return (abbr if short else full)[month - 1]


def fmt_day(day: dt.date, lang: str, year: bool = False) -> str:
    if lang == "fr":
        text = f"{'1er' if day.day == 1 else day.day} {month_name(day.month, 'fr', short=True)}"
    else:
        text = f"{month_name(day.month, 'en', short=True)} {day.day}"
    if year:
        text += f" {day.year}" if lang == "fr" else f", {day.year}"
    return text


def fmt_range(start: dt.date, end: dt.date, lang: str) -> str:
    if start == end:
        return fmt_day(end, lang, year=True)
    if lang == "fr":
        return f"{fmt_day(start, lang)} – {fmt_day(end, lang, year=True)}"
    return f"{fmt_day(start, lang)} – {fmt_day(end, lang)}, {end.year}"


def month_end(day: dt.date) -> dt.date:
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def add_months(day: dt.date, months: int) -> dt.date:
    index = day.year * 12 + day.month - 1 + months
    return dt.date(index // 12, index % 12 + 1, 1)


# ---------------------------------------------------------------- periods

def resolve_period(kind: str, first: dt.date, last: dt.date, days: int = 30, week: Optional[str] = None,
                   month: Optional[str] = None, year: Optional[int] = None) -> Optional[dict]:
    """The calendar window of a card, from the first and last day with data.

    kind: days (the last N days), week (Monday to Sunday), month, year, all (everything on disk).
    Without an explicit week / month / year: the last complete week or month that has data, else the current
    one so far; the current year so far (the previous one during the first 14 days of January).
    Returns start, end (never after `last`), full_end, partial (the period is not over), prev (the window to
    compare with: same length, or the same days of the previous period when this one is partial), slug."""
    if kind not in PERIODS:
        raise ValueError(f"period must be one of {', '.join(PERIODS)}")
    prev: Optional[Tuple[dt.date, dt.date]] = None
    if kind == "days":
        days = max(1, days)
        start, full_end = last - dt.timedelta(days=days - 1), last
        prev = (start - dt.timedelta(days=days), start - dt.timedelta(days=1))
        slug = f"last{days}-{last.isoformat()}"
    elif kind == "week":
        if week:
            y, w = week.upper().split("-W")
            start = dt.date.fromisocalendar(int(y), int(w), 1)
        else:
            sunday = last - dt.timedelta(days=(last.weekday() + 1) % 7)
            start = sunday - dt.timedelta(days=6) if sunday >= first else last - dt.timedelta(days=last.weekday())
        full_end = start + dt.timedelta(days=6)
        prev = (start - dt.timedelta(days=7), start - dt.timedelta(days=1))
        iso = start.isocalendar()
        slug = f"{iso[0]}-W{iso[1]:02d}"
    elif kind == "month":
        if month:
            y, m = (int(x) for x in month.split("-"))
            start = dt.date(y, m, 1)
        else:
            current = last.replace(day=1)
            start = current if last == month_end(last) or add_months(current, -1) < first.replace(day=1) \
                else add_months(current, -1)
        full_end = month_end(start)
        p_start = add_months(start, -1)
        prev = (p_start, month_end(p_start))
        slug = f"{start.year}-{start.month:02d}"
    elif kind == "year":
        y = year or (last.year - 1 if last.month == 1 and last.day <= 14 and last.year - 1 >= first.year else last.year)
        start, full_end = dt.date(y, 1, 1), dt.date(y, 12, 31)
        prev = (dt.date(y - 1, 1, 1), dt.date(y - 1, 12, 31))
        slug = str(y)
    else:
        start, full_end = first, last
        slug = f"all-{last.isoformat()}"
    if start > last:
        return None
    end = min(full_end, last)
    partial = end < full_end
    if partial and prev:   # compare the same number of days
        prev = (prev[0], min(prev[1], prev[0] + (end - start)))
    return {"kind": kind, "start": start, "end": end, "full_end": full_end, "partial": partial, "prev": prev,
            "slug": slug, "days": (end - start).days + 1}


def period_labels(p: dict, t: dict, lang: str, since_launch: bool) -> Tuple[str, str, str]:
    """(kicker, story title, what the change is compared with)."""
    kind, start = p["kind"], p["start"]
    if kind == "days":
        return (t["kicker_days"].format(days=p["days"]), t["title_days"].format(days=p["days"]),
                t["prev_days"].format(days=p["days"]))
    if kind == "week":
        week = start.isocalendar()[1]
        return t["kicker_week"].format(week=week), t["title_week"].format(week=week), t["prev_week"]
    if kind == "month":
        name = month_name(start.month, lang)
        prev_name = month_name(p["prev"][0].month, lang)
        title = t["title_month"].format(month=name[:1].upper() + name[1:], year=start.year)
        return (t["kicker_month"].format(month=name.upper(), year=start.year), title,
                t["prev_month_partial" if p["partial"] else "prev_month"].format(month=prev_name))
    if kind == "year":
        return (t["kicker_year"].format(year=start.year), t["title_year"].format(year=start.year),
                t["prev_year_partial" if p["partial"] else "prev_year"].format(year=start.year - 1))
    key = "launch" if since_launch else "all"
    return t["kicker_" + key], t["title_" + key], ""


# ---------------------------------------------------------------- data

def card_data(cfg, app, days: int = 30, absolute: bool = False, lang: str = "en", curve_days: int = 60,
              period: str = "days", week: Optional[str] = None, month: Optional[str] = None,
              year: Optional[int] = None) -> dict:
    """Everything the card and the story show, computed from files already on disk."""
    t = TEXT.get(lang, TEXT["en"])
    d = AppData(cfg, app)
    card = {"app": d.name, "days": days, "absolute": absolute, "lang": lang, "tiles": [], "sources": [],
            "curve": [], "headline": None, "kind": period, "notes": []}

    # downloads per day: Sales (Pacific, up to 365 days back) when available, else Analytics (UTC)
    kinds = A.sales_by_kind(d.sales_rows)
    if d.sales_days:
        series, have, clock = kinds["download"], list(d.sales_days), "Pacific"
    else:
        series = A.total_series(d.by_source)
        have, clock = sorted(series), "UTC"
    card["clock"] = clock
    if not have:
        return card
    first, last = A.day(have[0]), A.day(have[-1])
    p = resolve_period(period, first, last, days, week, month, year)
    if p is None:
        card["error"] = "the period starts after the last day with data"
        return card
    released = A.day(d.released) if d.released else None
    if released and released > p["end"]:
        card["error"] = "the app was not released yet during this period"
        return card
    # where the data really starts: the release date when it falls inside the period and the data reaches it
    since_launch = bool(released and released >= p["start"] and released >= first)
    start = max(p["start"], first, released or p["start"])
    kicker, title, prev_label = period_labels(p, t, lang, since_launch)
    card.update({"start": start.isoformat(), "end": p["end"].isoformat(), "period_start": p["start"].isoformat(),
                 "partial": p["partial"], "since_launch": since_launch, "slug": p["slug"], "kicker": kicker,
                 "title": title, "days": (p["end"] - start).days + 1})
    if start > p["start"] and not since_launch:
        card["since"] = start.isoformat()

    # downloads, and the change vs the previous window when the data covers all of it
    now = sum(series.get(x.isoformat(), 0) for x in A.days_between(start, p["end"]))
    card["downloads"] = {"now": now}
    change = None
    prev = p["prev"]
    if prev and start == p["start"] and (not released or released <= prev[0]):
        length = (prev[1] - prev[0]).days + 1
        if A.covered(have, prev[1], length):
            before = A.window(series, prev[1], length)
            change = A.pct_change(now, before)
            card["downloads"].update({"before": before, "change": change,
                                      "prev": [prev[0].isoformat(), prev[1].isoformat()]})

    # curve: 7-day average (last `curve_days` days for short periods), weekly sums for a long year / all
    floor = max(first, released or first)
    if p["kind"] in ("year", "all"):
        span = A.days_between(start, p["end"])
    else:
        span = [x for x in A.days_between(p["end"] - dt.timedelta(days=curve_days - 1), p["end"]) if x >= floor]
    values = [series.get(x.isoformat(), 0) for x in span]
    span_text = (t["last_n"].format(n=len(span)) if p["kind"] not in ("year", "all") or not span
                 else fmt_range(span[0], span[-1], lang))
    if len(span) > 120:
        card["curve"] = [round(v, 1) for v in index_to_peak(weekly_sums(values))]
        card["curve_label"] = t["curve_week"].format(span=span_text)
    else:
        card["curve"] = [round(v, 1) for v in index_to_peak(trailing_mean(values))]
        card["curve_label"] = t["curve_avg"].format(span=span_text)
    card["curve_days"] = len(span)

    # sources (Analytics, UTC): the part of a calendar period the Analytics Reports cover; for the last N days,
    # the last N days of Analytics (they end a day or two before the Sales reports)
    summary = None
    if d.by_source:
        a_first, a_last = A.day(min(d.by_source)), A.day(max(d.by_source))
        if p["kind"] == "days":
            s_start, s_end = max(a_first, a_last - dt.timedelta(days=p["days"] - 1)), a_last
        else:
            s_start, s_end = max(start, a_first), min(p["end"], a_last)
        if s_start <= s_end:
            summary = d.referrers((s_end - s_start).days + 1, s_end)
    if summary and summary["first_downloads"]:
        card["sources_window"] = [summary["start"], summary["end"]]
        other = 0.0
        for source, share in summary["share_by_type"].items():
            key = SOURCE_KEY.get(source)
            if not key or share < 0.01:
                other += share
                continue
            label = t[key]
            if key == "referrer" and summary["top_referrer"]:
                label += f" ({t['top'].format(name=summary['top_referrer'])})"
            item = {"key": key, "label": label, "share": share}
            if absolute:
                item["count"] = summary["by_type"][source]
            card["sources"].append(item)
        if other >= 0.005:
            card["sources"].append({"key": "other", "label": t["other"], "share": other})
        ref = summary["share_by_type"].get("App referrer", 0)
        search = summary["share_by_type"].get("App Store search", 0)
        if summary["top_referrer"] and summary["top_referrer_is_ai"] and ref >= 0.15:
            card["headline"] = {"value": fmt_pct(ref * 100), "text": t["referrer_head"],
                                "sub": t["referrer_sub"].format(name=summary["top_referrer"])}
        elif change is not None and abs(change) >= 20:
            card["headline"] = {"value": fmt_pct(change, signed=True),
                                "text": t["growth_head"].format(prev=prev_label), "sub": ""}
        elif search >= 0.3:
            card["headline"] = {"value": fmt_pct(search * 100), "text": t["search_head"], "sub": ""}
    if card["headline"] is None and change is not None:
        card["headline"] = {"value": fmt_pct(change, signed=True), "text": t["growth_head"].format(prev=prev_label),
                            "sub": ""}

    # tiles, in order of interest; the card shows 3
    tiles = card["tiles"]
    if absolute:
        tiles.append({"key": "total", "value": fmt_int(now, lang), "label": t["total"]})
    if change is not None:
        tiles.append({"key": "change", "value": fmt_pct(change, signed=True),
                      "label": t["downloads"].format(prev=prev_label)})
    if p["kind"] in ("year", "all") and now:
        by_month = Counter()
        for x in A.days_between(start, p["end"]):
            by_month[(x.year, x.month)] += series.get(x.isoformat(), 0)
        if len([m for m, n in by_month.items() if n]) >= 2:
            (y, m), n = max(by_month.items(), key=lambda item: (item[1], item[0]))
            name = month_name(m, lang, short=True) + (f" {y}" if y != p["end"].year else "")
            tiles.append({"key": "best_month", "value": name[:1].upper() + name[1:],
                          "label": t["best_month"].format(share=fmt_pct(n / now * 100))})
    usage = A.usage_window(d.sessions, d.installs, cfg.provisional_days, cfg.cohort_days)
    if usage:
        u_first, _, u_last, _ = usage
        r_start = max(start, u_first)
        base, active = A.cohorts(d.installs), A.active_by_age(d.sessions, u_last)
        shown = False
        for n, key in ((1, "return1"), (7, "return7")):
            cohort_days = A.days_between(r_start, min(p["end"], u_last - dt.timedelta(days=n)))
            k, b = sum(active[c][n] for c in cohort_days), sum(base[c] for c in cohort_days)
            if b >= cfg.min_sample:
                tiles.append({"key": key, "value": fmt_pct(k / b * 100), "label": t[key]})
                shown = True
        if shown:
            card["return_window"] = r_start.isoformat()
            if r_start > start:
                card["notes"].append(t["return_note"].format(date=fmt_day(r_start, lang)))
    if d.sales_rows:
        countries = A.sales_breakdown(d.sales_rows, "Country Code", start, p["end"])
        total = sum(countries.values())
        if total:
            top = countries.most_common(3)
            tiles.append({"key": "countries", "value": fmt_pct(sum(n for _, n in top) / total * 100),
                          "label": t["countries"].format(list=", ".join(c for c, _ in top))})
    card["all_tiles"] = list(tiles)
    card["tiles"] = tiles[:3]
    return card


# ---------------------------------------------------------------- drawing helpers

def wrap(text: str, size: int, width: int, em: float = 0.53) -> List[str]:
    """Greedy line wrap using an average glyph width of 0.53 em (system UI font; about 0.6 for large bold text)."""
    limit = max(8, int(width / (size * em)))
    lines, line = [], ""
    for word in [w for w in text.split(" ") if w]:      # split on spaces only: no-break spaces hold
        if line and len(line) + 1 + len(word) > limit:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    if line:
        lines.append(line)
    return lines


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[:limit - 1] + "…"


def date_line(card: dict) -> str:
    if not card.get("end"):
        return ""
    t = TEXT.get(card["lang"], TEXT["en"])
    text = fmt_range(A.day(card["start"]), A.day(card["end"]), card["lang"])
    sep = "\u00a0· "        # the dot stays with the words before it when the line wraps
    if card.get("since_launch") and card.get("kind") != "all":
        text += sep + t["since_launch"]
    elif card.get("since"):
        text += sep + t["since"].format(date=fmt_day(A.day(card["since"]), card["lang"]))
    if card.get("partial"):
        text += sep + t["so_far"]
    return text


def sources_title(card: dict) -> str:
    title = TEXT.get(card["lang"], TEXT["en"])["sources"]
    window = card.get("sources_window")
    if window and (window[0] != card.get("start") or window[1] != card.get("end")):
        title += f" ({fmt_range(A.day(window[0]), A.day(window[1]), card['lang'])})"
    return title


def curve_svg(curve: List[float], x: float, top: float, width: float, height: float, stroke: int = 5,
              fill_opacity: float = 0.10, dot: bool = True) -> List[str]:
    if len(curve) < 2:
        return []
    pts = [(x + i * width / (len(curve) - 1), top + height - v / 100 * height) for i, v in enumerate(curve)]
    line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
    out = [f'<line x1="{x}" y1="{top + height}" x2="{x + width}" y2="{top + height}" stroke="{LINE}" stroke-width="2"/>',
           f'<polygon points="{x},{top + height} {line} {x + width},{top + height}" fill="{ACCENT}" '
           f'fill-opacity="{fill_opacity}"/>',
           f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="{stroke}" stroke-linejoin="round" '
           f'stroke-linecap="round"/>']
    if dot:
        lx, ly = pts[-1]
        out.append(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="{stroke + 3}" fill="{ACCENT}"/>')
    return out


SHADES = [1.0, 0.5, 0.26, 0.13, 0.07]


def stacked_bar(sources: List[dict], x: float, y: float, width: float, height: int, clip_id: str) -> List[str]:
    out = [f'<clipPath id="{clip_id}"><rect x="{x}" y="{y}" width="{width}" height="{height}" rx="{height // 2}"/>'
           f'</clipPath>', f'<g clip-path="url(#{clip_id})">']
    bx = float(x)
    for i, s in enumerate(sources):
        w = max(3.0, s["share"] * width)
        out.append(f'<rect x="{bx:.1f}" y="{y}" width="{w + 0.5:.1f}" height="{height}" fill="{ACCENT}" '
                   f'fill-opacity="{SHADES[min(i, 4)]}"/>')
        bx += w
    out.append("</g>")
    return out


def source_value(card: dict, s: dict) -> str:
    return fmt_pct(s["share"] * 100) + (f' · {fmt_int(s["count"], card["lang"])}'
                                        if card["absolute"] and "count" in s else "")


# ---------------------------------------------------------------- the card (1080x1350)

def svg(card: dict) -> str:
    """Layout from top to bottom: title, headline, 3 tiles, a note, sources, curve, footer.
    The curve is dropped when there is no room left for it."""
    t = TEXT.get(card["lang"], TEXT["en"])
    out: List[str] = []
    add = out.append
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}">')
    add(f'<rect width="{W}" height="{H}" fill="{BG}"/>')
    x, inner = 80, W - 160
    kicker = card.get("kicker") or t["kicker_days"].format(days=card["days"])
    add(f'<text x="{x}" y="100" font-size="24" font-weight="600" letter-spacing="3" fill="{MUTED}">'
        f'{escape(kicker)}</text>')
    add(f'<text x="{x}" y="172" font-size="62" font-weight="700" fill="{INK}">{escape(clip(card["app"], 27))}</text>')
    add(f'<text x="{x}" y="218" font-size="28" fill="{MUTED}">{escape(date_line(card))}</text>')
    y = 250

    head = card.get("headline")
    if head:
        body = wrap(head["text"], 38, inner - 80)[:3]
        sub = wrap(head["sub"], 28, inner - 80)[:2] if head["sub"] else []
        height = 40 + 112 + 56 * len(body) - 10 + 44 * len(sub) + 40
        add(f'<rect x="{x}" y="{y}" width="{inner}" height="{height}" rx="34" fill="{CARD}"/>')
        yy = y + 40 + 112
        add(f'<text x="{x + 40}" y="{yy}" font-size="130" font-weight="700" fill="{ACCENT}" '
            f'letter-spacing="-3">{escape(head["value"])}</text>')
        yy += 6
        for line in body:
            yy += 50 if line is body[0] else 46
            add(f'<text x="{x + 40}" y="{yy}" font-size="38" font-weight="600" fill="{INK}">{escape(line)}</text>')
        for line in sub:
            yy += 44
            add(f'<text x="{x + 40}" y="{yy}" font-size="28" fill="{MUTED}">{escape(line)}</text>')
        y += height + 24

    tiles = card["tiles"][:3]
    gap, th = 16, 158
    tw = (inner - gap * (len(tiles) - 1)) // max(1, len(tiles))
    for i, tile in enumerate(tiles):
        tx = x + i * (tw + gap)
        add(f'<rect x="{tx}" y="{y}" width="{tw}" height="{th}" rx="26" fill="{CARD}"/>')
        add(f'<text x="{tx + 26}" y="{y + 72}" font-size="54" font-weight="700" fill="{INK}" '
            f'letter-spacing="-1">{escape(tile["value"])}</text>')
        for j, line in enumerate(wrap(tile["label"], 22, tw - 48)[:2]):
            add(f'<text x="{tx + 26}" y="{y + 108 + j * 27}" font-size="22" fill="{MUTED}">{escape(line)}</text>')
    if tiles:
        y += th + 8
    for note in card.get("notes", [])[:1]:
        add(f'<text x="{x}" y="{y + 30}" font-size="20" fill="{MUTED}">{escape(clip(note, 88))}</text>')
        y += 34

    sources = card["sources"]
    if sources:
        add(f'<text x="{x}" y="{y + 40}" font-size="28" font-weight="600" fill="{INK}">'
            f'{escape(clip(sources_title(card), 64))}</text>')
        y += 58
        out.extend(stacked_bar(sources, x, y, inner, 24, "bar"))
        y += 24
        for i, s in enumerate(sources[:4]):
            cy = y + 46 + i * 40
            add(f'<circle cx="{x + 9}" cy="{cy - 9}" r="9" fill="{ACCENT}" fill-opacity="{SHADES[min(i, 4)]}"/>')
            add(f'<text x="{x + 30}" y="{cy}" font-size="25" fill="{INK}">{escape(clip(s["label"], 62))}</text>')
            add(f'<text x="{x + inner}" y="{cy}" font-size="25" font-weight="700" fill="{INK}" '
                f'text-anchor="end">{escape(source_value(card, s))}</text>')
        y += 46 + (min(len(sources), 4) - 1) * 40

    curve = card["curve"]
    footer_top = H - 96
    if len(curve) >= 7 and footer_top - y >= 150:
        label = card.get("curve_label") or t["curve_avg"].format(span=t["last_n"].format(n=len(curve)))
        add(f'<text x="{x}" y="{y + 44}" font-size="22" fill="{MUTED}">{escape(clip(label, 80))}</text>')
        top = y + 62
        out.extend(curve_svg(curve, x, top, inner, footer_top - 28 - top))

    add(f'<text x="{x}" y="{H - 66}" font-size="22" fill="{MUTED}">'
        f'{escape(t["footer_abs"] if card["absolute"] else t["footer"])}</text>')
    add(f'<text x="{x}" y="{H - 34}" font-size="22" font-weight="600" fill="{INK}">{escape(t["made"])}</text>')
    add("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- the story (3 to 5 slides, 1080x1920)

def _slide(body: List[str], footer: Optional[str]) -> str:
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{SW}" height="{SH}" viewBox="0 0 {SW} {SH}" '
           f'font-family="{FONT}">', f'<rect width="{SW}" height="{SH}" fill="{BG}"/>']
    out += body
    if footer:
        out.append(f'<text x="90" y="{SH - 80}" font-size="26" font-weight="600" fill="{MUTED}">{escape(footer)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def _lines(lines: List[str], x: int, y: int, size: int, step: int, fill: str, weight: int = 400) -> List[str]:
    return [f'<text x="{x}" y="{y + i * step}" font-size="{size}" font-weight="{weight}" fill="{fill}">'
            f'{escape(line)}</text>' for i, line in enumerate(lines)]


def story(card: dict) -> List[str]:
    """Slides: intro, headline, downloads over time, sources and return, outro. A slide without data is left
    out, so a story has 3 to 5 slides."""
    t = TEXT.get(card["lang"], TEXT["en"])
    x, inner = 90, SW - 180
    footer = "app-store-skills · " + REPO
    every = card.get("all_tiles", card["tiles"])
    slides: List[str] = []

    # 1. intro: period, app, dates, the curve as a backdrop
    body = [f'<text x="{x}" y="330" font-size="28" font-weight="600" letter-spacing="4" fill="{MUTED}">'
            f'{escape(clip(card.get("kicker") or "", 46))}</text>']
    name = wrap(card["app"], 84, inner, em=0.6)[:2]
    body += _lines(name, x, 450, 84, 96, INK, 700)
    y = 450 + 96 * (len(name) - 1) + 190
    title = wrap(card.get("title") or "", 130, inner, em=0.62)[:2]
    body += _lines(title, x, y, 130, 140, ACCENT, 700)
    y += 140 * (len(title) - 1) + 90
    dates = wrap(date_line(card), 40, inner)[:2]
    body += _lines(dates, x, y, 40, 52, MUTED)
    if len(card["curve"]) >= 7:
        top = max(1000, y + 52 * len(dates) + 160)
        body += curve_svg(card["curve"], x, top, inner, 1700 - top, stroke=6, fill_opacity=0.12)
    slides.append(_slide(body, footer))

    # 2. the headline
    head = card.get("headline")
    if head:
        body = [f'<text x="{x}" y="820" font-size="220" font-weight="700" fill="{ACCENT}" letter-spacing="-6">'
                f'{escape(head["value"])}</text>']
        lines = wrap(head["text"], 56, inner)[:4]
        body += _lines(lines, x, 950, 56, 70, INK, 700)
        if head["sub"]:
            body += _lines(wrap(head["sub"], 40, inner)[:3], x, 950 + 70 * len(lines) + 40, 40, 54, MUTED)
        slides.append(_slide(body, footer))

    # 3. downloads over time
    if len(card["curve"]) >= 7:
        body = _lines(wrap(t["story_growth"], 60, inner, em=0.6)[:2], x, 330, 60, 72, INK, 700)
        body += _lines(wrap(card.get("curve_label", ""), 30, inner)[:2], x, 420, 30, 40, MUTED)
        body += curve_svg(card["curve"], x, 520, inner, 620, stroke=7, fill_opacity=0.12)
        y = 1230
        for tile in [tl for tl in every if tl["key"] in ("total", "change", "best_month")][:2]:
            body.append(f'<rect x="{x}" y="{y}" width="{inner}" height="200" rx="36" fill="{CARD}"/>')
            body.append(f'<text x="{x + 44}" y="{y + 104}" font-size="88" font-weight="700" fill="{INK}" '
                        f'letter-spacing="-2">{escape(tile["value"])}</text>')
            body += _lines(wrap(tile["label"], 32, inner - 88)[:1], x + 44, y + 158, 32, 40, MUTED)
            y += 228
        slides.append(_slide(body, footer))

    # 4. where new users come from, and whether they come back
    returns = [tl for tl in every if tl["key"] in ("return1", "return7")][:2]
    if card["sources"] or returns:
        body, y = [], 330
        if card["sources"]:
            heading = wrap(t["story_sources"], 56, inner)[:2]
            body += _lines(heading, x, y, 56, 68, INK, 700)
            y += 68 * (len(heading) - 1)
            window = card.get("sources_window")
            if window:
                body += _lines([fmt_range(A.day(window[0]), A.day(window[1]), card["lang"])], x, y + 60, 32, 40, MUTED)
            y += 110
            body += stacked_bar(card["sources"], x, y, inner, 40, "sbar")
            y += 40
            for i, s in enumerate(card["sources"][:5]):
                cy = y + 90 + i * 80
                body.append(f'<circle cx="{x + 14}" cy="{cy - 13}" r="14" fill="{ACCENT}" '
                            f'fill-opacity="{SHADES[min(i, 4)]}"/>')
                body.append(f'<text x="{x + 46}" y="{cy}" font-size="34" fill="{INK}">{escape(clip(s["label"], 44))}</text>')
                body.append(f'<text x="{x + inner}" y="{cy}" font-size="42" font-weight="700" fill="{INK}" '
                            f'text-anchor="end">{escape(source_value(card, s))}</text>')
            y += 90 + 80 * min(len(card["sources"]), 5) + 20
        if returns:
            body += _lines([t["story_return"]], x, y + 40, 48, 60, INK, 700)
            y += 90
            gap = 30
            tw = (inner - gap * (len(returns) - 1)) // len(returns)
            for i, tile in enumerate(returns):
                tx = x + i * (tw + gap)
                body.append(f'<rect x="{tx}" y="{y}" width="{tw}" height="270" rx="36" fill="{CARD}"/>')
                body.append(f'<text x="{tx + 40}" y="{y + 130}" font-size="110" font-weight="700" fill="{ACCENT}" '
                            f'letter-spacing="-3">{escape(tile["value"])}</text>')
                body += _lines(wrap(tile["label"], 34, tw - 80)[:2], tx + 40, y + 194, 34, 42, MUTED)
            y += 300
            for note in card.get("notes", [])[:1]:
                body += _lines(wrap(note, 28, inner)[:2], x, y + 30, 28, 36, MUTED)
        slides.append(_slide(body, footer))

    # 5. outro
    body = [f'<text x="{x}" y="760" font-size="44" fill="{MUTED}">{escape(t["outro_made"])}</text>',
            f'<text x="{x}" y="870" font-size="104" font-weight="700" fill="{INK}" letter-spacing="-2">'
            f'app-store-skills</text>',
            f'<text x="{x}" y="960" font-size="42" font-weight="600" fill="{ACCENT}">{escape(REPO)}</text>']
    note = ("" if card["absolute"] else t["outro_pct"] + " ") + t["outro_sub"]
    body += _lines(wrap(note, 34, inner)[:3], x, 1080, 34, 46, MUTED)
    body.append(f'<rect x="{x}" y="1330" width="{inner}" height="130" rx="36" fill="{CARD}"/>')
    body += _lines([clip(t["outro_ask"], 46)], x + 44, 1410, 38, 46, INK, 600)
    slides.append(_slide(body, None))
    return slides


# ---------------------------------------------------------------- HTML pages

PAGE_STYLE = f"""
  :root {{ color-scheme: light; }}
  body {{ margin: 0; background: {BG}; font-family: {FONT}; color: {INK}; }}
  main {{ max-width: 540px; margin: 0 auto; padding: 24px 16px 48px; }}
  svg {{ width: 100%; height: auto; display: block; border-radius: 24px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .row {{ display: flex; gap: 12px; margin-top: 16px; align-items: center; flex-wrap: wrap; }}
  button {{ font: inherit; font-weight: 600; border: 0; border-radius: 999px; padding: 10px 18px;
           background: {ACCENT}; color: #fff; cursor: pointer; }}
  p {{ color: {MUTED}; font-size: 14px; line-height: 1.5; }}
"""

SAVE_JS = """
function savePng(svg, width, height, name) {
  var data = new XMLSerializer().serializeToString(svg);
  var img = new Image();
  img.onload = function () {
    var canvas = document.createElement('canvas');
    canvas.width = width; canvas.height = height;
    canvas.getContext('2d').drawImage(img, 0, 0, width, height);
    canvas.toBlob(function (blob) {
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = name;
      a.click();
    }, 'image/png');
  };
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(data);
}
"""


def html(card: dict, svg_text: str) -> str:
    title = escape(f"{card['app']} · App Store Wrapped")
    return f"""<!doctype html>
<html lang="{card['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{PAGE_STYLE}</style>
</head>
<body>
<main>
  <div class="card" id="card">{svg_text}</div>
  <div class="row"><button id="save">Save PNG ({W}×{H})</button></div>
  <p>Built locally from your App Store Connect data. Nothing was uploaded. Share it with #buildinpublic.</p>
</main>
<script>{SAVE_JS}
document.getElementById('save').addEventListener('click', function () {{
  savePng(document.querySelector('#card svg'), {W}, {H}, 'app-store-wrapped.png');
}});
</script>
</body>
</html>
"""


def story_html(card: dict, slides: List[str]) -> str:
    title = escape(f"{card['app']} · App Store Wrapped story")
    bars = "".join('<span><i></i></span>' for _ in slides)
    frames = "".join(f'<div class="slide{" on" if i == 0 else ""}">{s}</div>' for i, s in enumerate(slides))
    return f"""<!doctype html>
<html lang="{card['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>{PAGE_STYLE}
  .stage {{ position: relative; aspect-ratio: {SW} / {SH}; cursor: pointer; user-select: none; }}
  .slide {{ position: absolute; inset: 0; opacity: 0; transition: opacity .45s ease; }}
  .slide.on {{ opacity: 1; }}
  .bars {{ display: flex; gap: 6px; margin-bottom: 12px; }}
  .bars span {{ flex: 1; height: 4px; border-radius: 2px; background: {LINE}; overflow: hidden; }}
  .bars i {{ display: block; height: 100%; width: 0; background: {ACCENT}; }}
  .bars span.done i {{ width: 100%; }}
</style>
</head>
<body>
<main>
  <div class="bars">{bars}</div>
  <div class="stage" id="stage">{frames}</div>
  <div class="row"><button id="save">Save {len(slides)} PNG ({SW}×{SH})</button></div>
  <p>Tap the right side for the next slide, the left side to go back (or use the arrow keys).
     Built locally from your App Store Connect data. Nothing was uploaded.</p>
</main>
<script>{SAVE_JS}
var slides = document.querySelectorAll('.slide'), bars = document.querySelectorAll('.bars span'), at = 0, timer;
function show(i) {{
  at = Math.max(0, Math.min(slides.length - 1, i));
  slides.forEach(function (s, j) {{ s.classList.toggle('on', j === at); }});
  bars.forEach(function (b, j) {{ b.classList.toggle('done', j <= at); }});
}}
function auto() {{ timer = setInterval(function () {{ if (at < slides.length - 1) show(at + 1); else clearInterval(timer); }}, 5000); }}
document.getElementById('stage').addEventListener('click', function (e) {{
  clearInterval(timer);
  var r = this.getBoundingClientRect();
  show(e.clientX - r.left < r.width / 3 ? at - 1 : at + 1);
}});
document.addEventListener('keydown', function (e) {{
  if (e.key === 'ArrowRight') {{ clearInterval(timer); show(at + 1); }}
  if (e.key === 'ArrowLeft') {{ clearInterval(timer); show(at - 1); }}
}});
document.getElementById('save').addEventListener('click', function () {{
  slides.forEach(function (s, j) {{
    setTimeout(function () {{ savePng(s.querySelector('svg'), {SW}, {SH}, 'app-store-wrapped-' + (j + 1) + '.png'); }}, j * 400);
  }});
}});
show(0); auto();
</script>
</body>
</html>
"""


# ---------------------------------------------------------------- PNG

BROWSERS = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "microsoft-edge", "brave-browser",
]


def png_size(path: str) -> Optional[Tuple[int, int]]:
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def find_browser() -> Optional[str]:
    for candidate in BROWSERS:
        if os.path.isabs(candidate) and os.access(candidate, os.X_OK):
            return candidate
        if not os.path.isabs(candidate) and shutil.which(candidate):
            return shutil.which(candidate)
    return None


def render_png(svg_path: str, png_path: str, run=subprocess.run, size: Tuple[int, int] = (W, H)) -> Optional[str]:
    """Render the SVG to a PNG of exactly `size`. Returns the method used, or None."""
    width, height = size
    browser = find_browser()
    if browser:
        profile = tempfile.mkdtemp(prefix="wrapped-chrome-")
        try:
            run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                 "--no-default-browser-check", f"--user-data-dir={profile}", "--force-device-scale-factor=1",
                 f"--window-size={width},{height}", f"--screenshot={png_path}", "file://" + os.path.abspath(svg_path)],
                capture_output=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        if png_size(png_path) == (width, height):
            return "headless browser"
    if shutil.which("qlmanage"):
        folder = tempfile.mkdtemp(prefix="wrapped-ql-")
        try:
            run(["qlmanage", "-t", "-s", str(max(width, height)), "-o", folder, svg_path], capture_output=True,
                timeout=60)
            made = glob.glob(os.path.join(folder, "*.png"))
            if made and png_size(made[0]):
                shutil.move(made[0], png_path)
                return "Quick Look"
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            shutil.rmtree(folder, ignore_errors=True)
    return None


def write(cfg, app, days: int = 30, absolute: bool = False, lang: str = "en", out_dir: Optional[str] = None,
          png: bool = True, period: str = "days", week: Optional[str] = None, month: Optional[str] = None,
          year: Optional[int] = None, with_story: bool = False) -> Dict[str, object]:
    """Write the card (and the story) to <out_dir>/wrapped-<period>[-<lang>].{svg,html,png}."""
    card = card_data(cfg, app, days, absolute, lang, period=period, week=week, month=month, year=year)
    paths: Dict[str, object] = {"svg": None, "html": None, "png": None, "png_method": None, "story": None,
                                "card": card}
    if not card.get("end") or card.get("error"):
        return paths
    folder = ensure_dir(out_dir or os.path.join(cfg.app_dir(app.app_id), "wrapped"))
    stem = os.path.join(folder, f"wrapped-{card['slug']}" + ("" if lang == "en" else f"-{lang}"))
    svg_text = svg(card)
    paths.update({"svg": stem + ".svg", "html": stem + ".html"})
    with open(stem + ".svg", "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(stem + ".html", "w", encoding="utf-8") as f:
        f.write(html(card, svg_text))
    if png:
        method = render_png(stem + ".svg", stem + ".png")
        if method:
            paths["png"], paths["png_method"] = stem + ".png", method
    if with_story:
        slides = story(card)
        made: Dict[str, object] = {"html": stem + "-story.html", "svgs": [], "pngs": []}
        with open(stem + "-story.html", "w", encoding="utf-8") as f:
            f.write(story_html(card, slides))
        for i, slide in enumerate(slides, 1):
            path = f"{stem}-story-{i}.svg"
            with open(path, "w", encoding="utf-8") as f:
                f.write(slide)
            made["svgs"].append(path)
            if png and render_png(path, path[:-4] + ".png", size=(SW, SH)):
                made["pngs"].append(path[:-4] + ".png")
        paths["story"] = made
    return paths
