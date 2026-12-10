"""A shareable "Wrapped" for the last N days, a week, a month, a year or everything since launch: a card
(1080x1350) and a story (3 to 5 scenes, 1080x1920), animated, saved as PNG and MP4.

Percentages, indices and shares only by default, so a developer can post it without revealing volumes.
`absolute=True` adds the counts. Every block states its own window when the data behind it is shorter than the
period (Sales reports go back 365 days; Analytics Reports only start on the day they were requested).
The animation is motion.js; a headless Chrome / Chromium / Edge / Brave saves its PNG and MP4 files when one is
installed. Without one, the HTML pages play and save them (Chrome, Edge or Safari), and a static SVG card is
rendered to PNG by macOS Quick Look.
"""
from __future__ import annotations

import calendar
import math
import datetime as dt
import glob
import os
import re
import shutil
import struct
import subprocess
import unicodedata
import tempfile
from collections import Counter
from typing import Dict, List, Optional, Tuple
from xml.sax.saxutils import escape

from . import analysis as A
from .browser import find_browser
from .fetch import ensure_dir
from .report import AppData

W, H = 1080, 1350          # card
SW, SH = 1080, 1920        # story slide
REPO = "github.com/nicovlr/app-store-wrapped"   # installs the Wrapped on its own
ACCENT = "#FF4B1F"         # one accent, used as a full colour field; text on it is ink
INK, MUTED, BG = "#111111", "#6e6e73", "#f5f5f7"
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
        "referrer_label": "Top referrer named by Apple",
        "intro_top": "App Store", "intro_title": "Wrapped",
        "big_days": "{days} days", "big_week": "W{week}",
        "best_label": "Best month", "best_text": "of all downloads",
        "outro_head": "Make|yours.", "outro_ask_label": "Ask Claude",
        "outro_free": "Free and open source. It runs on your Mac; nothing is uploaded.",
        "short_search": "Search", "short_browse": "Browse", "short_referrer": "Other apps",
        "short_web": "Websites", "short_other": "Other",
        "ui_replay": "Replay", "ui_video": "Save video", "ui_image": "Save image", "ui_share": "Share",
        "ui_colour": "Card colour", "ui_share_text": "My App Store Wrapped, made with " + REPO,
        "ui_start": "Tap to start", "ui_sound_on": "Sound on", "ui_sound_off": "Sound off",
        "ui_prev": "Previous", "ui_next": "Next", "ui_play": "Play", "ui_pause": "Pause", "ui_paused": "Paused",
        "ui_mute": "Mute", "ui_unmute": "Unmute",
        "ui_silent": "Saved without sound: this browser cannot encode AAC audio.",
        "cover_kicker": "{app}, this is", "cover_title": "Your {big}|App Store|Wrapped",
        "cover_lede": "Where your users came from, when they showed up, and who stayed. One story, made from your "
                      "App Store data.",
        "cover_go": "Let's go",
        "ui_encoding": "Encoding…",
        "ui_note": "Tap the right side for the next part, the left side to go back; hold to pause. Made on this "
                   "Mac from App Store Connect data; nothing was uploaded.",
        "countries": "of downloads from {list}",
        "sources": "Where new users come from",
        "curve_avg": "First-time downloads, 7-day average, {span} (peak = 100)",
        "curve_week": "First-time downloads per week, {span} (peak = 100)",
        "last_n": "last {n} days",
        "footer": "Percentages only · official App Store Connect data",
        "footer_abs": "Official App Store Connect data",
        "made": "Made with app-store-wrapped · " + REPO,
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
        "outro_quote": "“make my App Store Wrapped”",
        "weekdays": "Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday",
        "fact_weekday": "of a week's downloads land on a {day}.",
        "fact_weekday_label": "Best day",
        "fact_day_one": "in the app on day one, for the median new user.",
        "fact_day_one_label": "Day one",
        "fact_os": "of new users were already on {os}.",
        "fact_os_label": "Early adopters",
        "fact_rank": "in App Store search for “{term}” ({country}).",
        "fact_rank_label": "Search rank",
        "fact_takeoff_label": "The takeoff",
        "fact_takeoff_head": "{quiet} quiet months. Then {month}.",
        "fact_takeoff": "of all downloads came in {month}.",
        "fact_faster": "And {month} is going even faster: {share} in {days} days.",
        "fact_peak_label": "Your biggest day",
        "fact_peak": "more downloads than on an average day.",
        "fact_world_label": "Around the world",
        "fact_world": "Downloaded in {count} countries.",
        "fact_rating_label": "What users say",
        "fact_rating": "average rating, in {count} countries.",
        "fact_rating_one": "average rating.",
        "fact_persona_label": "Your app's personality",
        "persona_rocket": "The Rocket", "persona_ai_pick": "The AI's Pick", "persona_globetrotter": "The Globetrotter",
        "persona_magnet": "The Magnet", "persona_search": "The Search Star", "persona_steady": "The Steady One",
        "persona_showcase": "The Showcase", "persona_word_of_mouth": "Word of Mouth",
        "persona_local_hero": "The Local Hero", "persona_newcomer": "The Newcomer",
        "why_showcase": "{share} found you while browsing the App Store.",
        "why_word_of_mouth": "{share} arrived through a shared link.",
        "why_local_hero": "{country}: {share} of your users.",
        "why_newcomer": "Launched on {date}.", "why_newcomer_world": "Launched on {date}, already in {count} countries.",
        "why_rocket": "{quiet} quiet months, then {share} of all downloads in {month}.",
        "why_ai_pick": "{name} sends you more users than any other app.",
        "why_globetrotter": "Users in {count} countries, none above {top}.",
        "why_magnet": "New users spend {value} in the app on day one.",
        "why_search": "{share} of new users found you by searching.",
        "why_steady": "No month above {share}: users came all year.",
        "poster_title": "{app}'s {big}", "poster_countries": "Top countries", "poster_sources": "Where they came from",
        "poster_month": "of the year in {month}", "poster_day_one": "on day one", "poster_rating": "average rating",
        "poster_rank": "in search, {country}", "poster_peak": "an average day, on {date}",
        "poster_referrer": "from links in other apps", "poster_make": "Make yours",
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
        "referrer_label": "Première app nommée par Apple",
        "intro_top": "App Store", "intro_title": "Wrapped",
        "big_days": "{days} jours", "big_week": "S{week}",
        "best_label": "Meilleur mois", "best_text": "de tous les téléchargements",
        "outro_head": "Faites|le vôtre.", "outro_ask_label": "Demandez à Claude",
        "outro_free": "Libre et gratuit. Tout se passe sur votre Mac, rien n'est envoyé.",
        "short_search": "Recherche", "short_browse": "Navigation", "short_referrer": "Autres apps",
        "short_web": "Sites web", "short_other": "Autre",
        "ui_replay": "Rejouer", "ui_video": "Enregistrer la vidéo", "ui_image": "Enregistrer l'image",
        "ui_share": "Partager", "ui_colour": "Couleur de la carte",
        "ui_share_text": "Mon App Store Wrapped, fait avec " + REPO,
        "ui_encoding": "Encodage…",
        "ui_start": "Touchez pour commencer", "ui_sound_on": "Son activé", "ui_sound_off": "Son coupé",
        "ui_prev": "Précédent", "ui_next": "Suivant", "ui_play": "Lecture", "ui_pause": "Pause", "ui_paused": "En pause",
        "ui_mute": "Couper le son", "ui_unmute": "Remettre le son",
        "ui_silent": "Enregistrée sans le son : ce navigateur ne sait pas encoder l'audio AAC.",
        "cover_kicker": "{app}, voici", "cover_title": "Votre App Store|Wrapped|{big}",
        "cover_lede": "D'où viennent vos utilisateurs, quand ils arrivent, et qui reste. Une story faite avec vos "
                      "données App Store.",
        "cover_go": "C'est parti",
        "ui_note": "Touchez à droite pour la suite, à gauche pour revenir ; maintenez pour mettre en pause. Fait "
                   "sur ce Mac à partir des données App Store Connect ; rien n'a été envoyé.",
        "countries": "des téléchargements : {list}",
        "sources": "D'où viennent les nouveaux utilisateurs",
        "curve_avg": "Premiers téléchargements, moyenne sur 7 jours, {span} (pic = 100)",
        "curve_week": "Premiers téléchargements par semaine, {span} (pic = 100)",
        "last_n": "{n} derniers jours",
        "footer": "Pourcentages seulement · données officielles App Store Connect",
        "footer_abs": "Données officielles App Store Connect",
        "made": "Fait avec app-store-wrapped · " + REPO,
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
        "outro_quote": "« fais mon App Store Wrapped »",
        "weekdays": "lundi|mardi|mercredi|jeudi|vendredi|samedi|dimanche",
        "fact_weekday": "des téléchargements de la semaine tombent un {day}.",
        "fact_weekday_label": "Meilleur jour",
        "fact_day_one": "dans l'app le premier jour, pour le nouvel utilisateur médian.",
        "fact_day_one_label": "Premier jour",
        "fact_os": "des nouveaux utilisateurs étaient déjà sous {os}.",
        "fact_os_label": "En avance",
        "fact_rank": "dans la recherche App Store pour « {term} » ({country}).",
        "fact_rank_label": "Classement",
        "fact_takeoff_label": "Le décollage",
        "fact_takeoff_head": "{quiet} mois calmes. Puis {month}.",
        "fact_takeoff": "de tous les téléchargements sont arrivés en {month}.",
        "fact_faster": "Et {month} va encore plus vite : {share} en {days} jours.",
        "fact_peak_label": "Votre plus gros jour",
        "fact_peak": "plus de téléchargements qu'un jour moyen.",
        "fact_world_label": "Le tour du monde",
        "fact_world": "Téléchargée dans {count} pays.",
        "fact_rating_label": "Ce qu'ils en disent",
        "fact_rating": "de moyenne, dans {count} pays.",
        "fact_rating_one": "de moyenne.",
        "fact_persona_label": "La personnalité de votre app",
        "persona_rocket": "La Fusée", "persona_ai_pick": "Le Chouchou des IA", "persona_globetrotter": "Le Globe-trotteur",
        "persona_magnet": "L'Aimant", "persona_search": "La Star de la recherche", "persona_steady": "Le Régulier",
        "persona_showcase": "La Vitrine", "persona_word_of_mouth": "Le Bouche-à-oreille",
        "persona_local_hero": "Le Champion local", "persona_newcomer": "La Nouvelle",
        "why_showcase": "{share} vous ont découvert en parcourant l'App Store.",
        "why_word_of_mouth": "{share} sont arrivés par un lien partagé.",
        "why_local_hero": "{country} : {share} de vos utilisateurs.",
        "why_newcomer": "Lancée le {date}.", "why_newcomer_world": "Lancée le {date}, déjà dans {count} pays.",
        "why_rocket": "{quiet} mois calmes, puis {share} de tous les téléchargements en {month}.",
        "why_ai_pick": "{name} vous envoie plus d'utilisateurs que n'importe quelle autre app.",
        "why_globetrotter": "Des utilisateurs dans {count} pays, aucun au-dessus de {top}.",
        "why_magnet": "Les nouveaux passent {value} dans l'app le premier jour.",
        "why_search": "{share} des nouveaux vous ont trouvé en cherchant.",
        "why_steady": "Aucun mois au-dessus de {share} : les utilisateurs sont venus toute l'année.",
        "poster_title": "{app} en {big}", "poster_countries": "Top pays", "poster_sources": "D'où ils viennent",
        "poster_month": "de l'année en {month}", "poster_day_one": "le premier jour", "poster_rating": "de moyenne",
        "poster_rank": "dans la recherche, {country}", "poster_peak": "un jour moyen, le {date}",
        "poster_referrer": "via des liens dans d'autres apps", "poster_make": "Faites le vôtre",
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
    """'Nov 9 – Dec 8, 2026', or with both years when the range crosses one: 'Dec 9, 2025 – Dec 8, 2026'."""
    if start == end:
        return fmt_day(end, lang, year=True)
    if start.year != end.year:
        return f"{fmt_day(start, lang, year=True)} – {fmt_day(end, lang, year=True)}"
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
            "curve": [], "headline": None, "kind": period, "notes": [], "icon": d.icon,
            "shots": list(getattr(d, "shots", []))}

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
    # the last N days of an app launched during them say how many days it really had
    shown = dict(p, days=(p["end"] - start).days + 1) if p["kind"] == "days" else p
    kicker, title, prev_label = period_labels(shown, t, lang, since_launch)
    card.update({"start": start.isoformat(), "end": p["end"].isoformat(), "period_start": p["start"].isoformat(),
                 "partial": p["partial"], "since_launch": since_launch, "slug": p["slug"], "kicker": kicker,
                 "title": title, "days": (p["end"] - start).days + 1})
    if start > p["start"] and not since_launch:
        card["since"] = start.isoformat()

    # downloads, and the change vs the previous window when the data covers all of it
    now = sum(series.get(x.isoformat(), 0) for x in A.days_between(start, p["end"]))
    card["downloads"] = {"now": now}
    if not now:
        card["error"] = "no first-time download during this period"
        return card
    # below cfg.min_sample downloads, a share or a change says more about chance than about the app, and the
    # percentages would let anyone count the downloads: the blocks that need more stay out
    enough = now >= cfg.min_sample
    change = None
    prev = p["prev"]
    if prev and start == p["start"] and (not released or released <= prev[0]):
        length = (prev[1] - prev[0]).days + 1
        before = A.window(series, prev[1], length) if A.covered(have, prev[1], length) else 0
        if before >= cfg.min_sample and enough:      # a change from or to a handful of downloads is noise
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
    if sum(values) < cfg.min_sample:     # a few downloads against their peak: each one would show as a step
        span = []
    span_text = (t["last_n"].format(n=len(span)) if p["kind"] not in ("year", "all") or not span
                 else fmt_range(span[0], span[-1], lang))
    last_i = max(1, len(span) - 1)
    if len(span) > 120:
        card["curve"] = [round(v, 1) for v in index_to_peak(weekly_sums(values))]
        card["curve_label"] = t["curve_week"].format(span=span_text)
        m = len(card["curve"])           # each weekly sum sits in the middle of its 7 days
        card["curve_x"] = [round((len(span) - 4 - 7 * (m - 1 - k)) / last_i, 4) for k in range(m)]
    elif span:
        card["curve"] = [round(v, 1) for v in index_to_peak(trailing_mean(values))]
        card["curve_label"] = t["curve_avg"].format(span=span_text)
        card["curve_x"] = [round(i / last_i, 4) for i in range(len(span))]
    card["curve_days"] = len(span)
    if span:
        card["curve_span"] = [span[0].isoformat(), span[-1].isoformat()]

    # sources (Analytics, UTC): the part of a calendar period the Analytics Reports cover; for the last N days,
    # the last N days of Analytics (they end a day or two before the Sales reports)
    summary = None
    if d.by_source:
        a_first, a_last = A.day(min(d.by_source)), A.day(max(d.by_source))
        if p["kind"] == "days" and (p["end"] - a_last).days <= 3:
            s_start, s_end = max(a_first, a_last - dt.timedelta(days=p["days"] - 1)), a_last
        else:      # a calendar period, or Analytics that stop well before it ends (no download since)
            s_start, s_end = max(start, a_first), min(p["end"], a_last)
        if s_start <= s_end:
            summary = d.referrers((s_end - s_start).days + 1, s_end)
    if summary and summary["first_downloads"] >= cfg.min_sample:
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
                                "sub": t["referrer_sub"].format(name=summary["top_referrer"]),
                                "label": t["referrer_label"], "name": summary["top_referrer"],
                                "kind": "referrer"}
        elif change is not None and abs(change) >= 20:
            card["headline"] = {"value": fmt_pct(change, signed=True),
                                "text": t["growth_head"].format(prev=prev_label), "sub": "", "kind": "change"}
        elif search >= 0.3:
            card["headline"] = {"value": fmt_pct(search * 100), "text": t["search_head"], "sub": "",
                                "kind": "search"}
    if card["headline"] is None and change is not None and round(change):
        card["headline"] = {"value": fmt_pct(change, signed=True), "text": t["growth_head"].format(prev=prev_label),
                            "sub": "", "kind": "change"}

    # tiles, in order of interest; the card shows 3
    tiles = card["tiles"]
    if absolute:
        tiles.append({"key": "total", "value": fmt_int(now, lang), "label": t["total"]})
    if change is not None and round(change):      # "+0 %" is not worth a tile
        tiles.append({"key": "change", "value": fmt_pct(change, signed=True),
                      "label": t["downloads"].format(prev=prev_label)})
    if p["kind"] in ("year", "all") and enough:
        by_month = Counter()
        for x in A.days_between(start, p["end"]):
            by_month[(x.year, x.month)] += series.get(x.isoformat(), 0)
        if len([m for m, n in by_month.items() if n]) >= 2:
            (y, m), n = max(by_month.items(), key=lambda item: (item[1], item[0]))
            name = month_name(m, lang, short=True) + (f" {y}" if y != p["end"].year else "")
            tiles.append({"key": "best_month", "value": name[:1].upper() + name[1:],
                          "label": t["best_month"].format(share=fmt_pct(n / now * 100))})
            card["best_month"] = {"year": y, "month": m, "share": n / now}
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
        # with three countries or fewer the top three are all of them: 100 % says nothing
        if total >= cfg.min_sample and len([c for c, n in countries.items() if n > 0]) > 3:
            top = countries.most_common(3)
            tiles.append({"key": "countries", "value": fmt_pct(sum(n for _, n in top) / total * 100),
                          "label": t["countries"].format(list=", ".join(c for c, _ in top))})
    card["all_tiles"] = list(tiles)
    card["tiles"] = tiles[:3]

    # facts for the story: the strongest weekday, time on day one, the newest OS, the best search position
    facts = card["facts"] = {}
    days_in = A.days_between(start, p["end"])
    wd = best_weekday(series, days_in) if enough else None
    if wd:
        name = t["weekdays"].split("|")[wd[0]]
        facts["weekday"] = {"day": wd[0], "name": name, "value": fmt_pct(wd[1] * 100),
                            "text": t["fact_weekday"].format(day=name), "label": t["fact_weekday_label"]}
    if usage:
        u_first, _, u_last, _ = usage
        minutes = A.first_day_minutes(d.sessions, max(start, u_first), min(p["end"], u_last))
        if len(minutes) >= cfg.min_sample:
            median = A.weighted_median(minutes)
            facts["day_one"] = {"minutes": round(median, 2), "value": fmt_duration(median),
                                "text": t["fact_day_one"], "label": t["fact_day_one_label"]}
    rows = [r for x in days_in for r in d.downloads.get(x.isoformat(), [])]
    if sum(A.num(r.get("Counts")) for r in rows if r.get("Download Type") == "First-time download") >= cfg.min_sample:
        os_share = newest_os(rows)
        if os_share:
            facts["os"] = {"name": os_share[0], "value": fmt_pct(os_share[1] * 100),
                           "text": t["fact_os"].format(os=os_share[0]), "label": t["fact_os_label"]}
    snap = next((s for date, s in reversed(d.ranks) if isinstance(s, dict)
                 and start <= A.day(date) <= p["end"] + dt.timedelta(days=3)), None)
    ranked = best_rank((snap or {}).get("keywords"))
    if ranked:
        facts["rank"] = {"rank": ranked[0], "term": ranked[1], "country": ranked[2], "value": f"#{ranked[0]}",
                         "text": t["fact_rank"].format(term=ranked[1], country=ranked[2]),
                         "label": t["fact_rank_label"]}

    # the year's story (a quiet start, then a takeoff), the biggest day, the world, the rating, a review
    total = sum(series.get(x.isoformat(), 0) for x in days_in)
    months = month_shares(series, days_in)
    if p["kind"] in ("year", "all") and total >= cfg.min_sample and len(months) >= 2:
        # every month's share, for the story's best-month scene (each month is a band as tall as its share)
        card["months"] = [{"year": m["year"], "month": m["month"], "label": month_name(m["month"], lang, short=True)
                           .rstrip("."), "name": month_name(m["month"], lang), "share": round(m["share"], 4)}
                          for m in months]
    if p["kind"] in ("year", "all") and total >= cfg.min_sample:
        up = takeoff(months)
        if up:
            best = up["month"]
            name = month_name(best["month"], lang)
            facts["takeoff"] = {
                "quiet": up["quiet"], "month": name, "value": fmt_pct(best["share"] * 100),
                "head": t["fact_takeoff_head"].format(quiet=up["quiet"], month=name),
                "text": t["fact_takeoff"].format(month=name), "label": t["fact_takeoff_label"],
                "before": fmt_pct(up["share"] * 100),        # the quiet months together
                "months": [{"label": month_name(m["month"], lang, short=True).rstrip("."), "share": round(m["share"], 4),
                            "name": month_name(m["month"], lang), "best": m is best} for m in months]}
            fast = faster(months, best)
            if fast:
                facts["takeoff"]["then"] = t["fact_faster"].format(
                    month=month_name(fast["month"], lang), share=fmt_pct(fast["share"] * 100), days=fast["days"])
    if total >= cfg.min_sample:
        top_day = biggest_day(series, days_in)
        if top_day:
            facts["peak"] = {"date": top_day[0].isoformat(), "name": fmt_day(top_day[0], lang),
                             "times": round(top_day[2]), "value": f"{round(top_day[2])}×",
                             "text": t["fact_peak"], "label": t["fact_peak_label"]}
    if d.sales_rows:
        countries = A.sales_breakdown(d.sales_rows, "Country Code", start, p["end"])
        reached = sum(countries.values())
        if reached >= cfg.min_sample:
            count = len([c for c, n in countries.items() if n > 0])
            facts["world"] = {"count": count, "text": t["fact_world"].format(count=count) if count >= 10 else "",
                              "label": t["fact_world_label"],
                              "top": [{"code": c, "share": round(n / reached, 4), "value": fmt_pct(n / reached * 100)}
                                      for c, n in countries.most_common(3)]}
    rated = store_rating((snap or {}).get("ratings"))
    quote = pick_quote(d.reviews or [], start, p["end"], lang)
    if rated or quote:
        facts["rating"] = {"label": t["fact_rating_label"], "value": "", "text": "", "quote": quote}
        if rated:
            shown = f"{math.floor(rated[0] * 10) / 10:.1f}"       # 4.96 shows as 4.9, never rounded up to 5.0
            facts["rating"].update({"stars": rated[0], "value": shown.replace(".", ",") if lang == "fr" else shown,
                                    "countries": rated[2],
                                    "text": t["fact_rating_one"] if rated[2] == 1 else
                                    t["fact_rating"].format(count=rated[2])})

    # a personality, from the strongest trait; the others it also has follow
    shares = summary["share_by_type"] if card["sources"] else {}        # the same threshold as the sources
    found = traits(facts, card["headline"], shares, months if enough else [], t,
                   start.isoformat() if since_launch else None, lang)
    if found:
        key, why = found[0]
        facts["persona"] = {"key": key, "name": t["persona_" + key], "why": why, "label": t["fact_persona_label"],
                            "also": [t["persona_" + k] for k, _ in found[1:]],
                            "country": facts["world"]["top"][0]["code"] if key == "local_hero" else ""}
    if not (card["headline"] or card["all_tiles"] or card["sources"] or card["curve"]
            or set(facts) - {"persona"}):
        card["error"] = (f"too few first-time downloads during this period to show anything (fewer than "
                         f"{cfg.min_sample}); try a longer one, such as --period year or --period all")
    return card


# ---------------------------------------------------------------- facts (percentages, a duration, a rank)

def best_weekday(series: Dict[str, float], days: List[dt.date]) -> Optional[Tuple[int, float]]:
    """(weekday 0 = Monday, its share of an average week's downloads) when one weekday clearly leads, else None.
    Each weekday is averaged over its own occurrences, so a period that is not whole weeks does not tilt it.
    Needs four of every weekday and a lead of at least 20 % over an even split (1/7)."""
    sums, seen = [0.0] * 7, [0] * 7
    for x in days:
        sums[x.weekday()] += series.get(x.isoformat(), 0)
        seen[x.weekday()] += 1
    if min(seen) < 4:
        return None
    means = [sums[i] / seen[i] for i in range(7)]
    total = sum(means)
    if not total:
        return None
    best = max(range(7), key=lambda i: (means[i], -i))
    share = means[best] / total
    return (best, share) if share >= 1.2 / 7 else None


OS_VERSION = re.compile(r"^(iOS|iPadOS|macOS|visionOS|watchOS|tvOS) (\d+)")


def newest_os(rows: List[dict], min_share: float = 0.05) -> Optional[Tuple[str, float]]:
    """("iOS 27", share) for the newest major version of the app's main OS that at least `min_share` of first-time
    downloads run (a beta used by a handful is skipped). Rows: App Downloads Standard."""
    by: Counter = Counter()
    for row in rows:
        if row.get("Download Type") != "First-time download":
            continue
        m = OS_VERSION.match(row.get("Platform Version") or "")
        if m:
            by[(m.group(1), int(m.group(2)))] += A.num(row.get("Counts"))
    if not by:
        return None
    family = Counter()
    for (name, _), n in by.items():
        family[name] += n
    name, total = family.most_common(1)[0]
    if not total:
        return None
    for major in sorted((v for (o, v) in by if o == name), reverse=True):
        share = by[(name, major)] / total
        if share >= min_share:
            return f"{name} {major}", share
    return None


def best_rank(keywords: Dict[str, object], top: int = 10) -> Optional[Tuple[int, str, str]]:
    """(position, term, COUNTRY) of the best keyword position in the top `top`, from a ranks snapshot
    ({"de:fotos ordnen": 3, ...}); ties go to the first term in alphabetical order."""
    found = sorted((v, k) for k, v in (keywords or {}).items() if isinstance(v, int) and 1 <= v <= top and ":" in k)
    if not found:
        return None
    rank, key = found[0]
    country, term = key.split(":", 1)
    return rank, term, country.upper()


def traits(facts: dict, headline: Optional[dict], sources: Dict[str, float], months: List[dict], t: dict,
           launched: Optional[str] = None, lang: str = "en") -> List[Tuple[str, str]]:
    """The app's traits, strongest first, each with the sentence that proves it: a takeoff (the rocket), an AI as the
    top referrer, users spread over 20 countries or more with none above 25 %, 10 minutes or more on day one, 30 %
    or more from browsing the App Store, 40 % or more from links (web and other apps) when the top referrer is not
    an AI, one country with half the users or more, half of new users or more from search, no month above 20 % over
    six months or more. With none of these, an app launched during the period is the newcomer.
    `sources` are the shares by source type (Analytics names); `launched` is the release date when it falls in the
    period. The local hero's sentence keeps "{country}" for the page to name the country in its language."""
    found = []
    if "takeoff" in facts:
        f = facts["takeoff"]
        found.append(("rocket", t["why_rocket"].format(quiet=f["quiet"], share=f["value"], month=f["month"])))
    if (headline or {}).get("kind") == "referrer":
        found.append(("ai_pick", t["why_ai_pick"].format(name=headline["name"])))
    world = facts.get("world")
    if world and world["count"] >= 20 and world["top"][0]["share"] <= 0.25:
        found.append(("globetrotter", t["why_globetrotter"].format(count=world["count"],
                                                                     top=world["top"][0]["value"])))
    if "day_one" in facts and facts["day_one"]["minutes"] >= 10:
        found.append(("magnet", t["why_magnet"].format(value=facts["day_one"]["value"])))
    browse = sources.get("App Store browse", 0)
    if browse >= 0.3:
        found.append(("showcase", t["why_showcase"].format(share=fmt_pct(browse * 100))))
    links = sources.get("App referrer", 0) + sources.get("Web referrer", 0)
    if links >= 0.4 and (headline or {}).get("kind") != "referrer":
        found.append(("word_of_mouth", t["why_word_of_mouth"].format(share=fmt_pct(links * 100))))
    if world and world["top"][0]["share"] >= 0.5:
        found.append(("local_hero", t["why_local_hero"].format(country="{country}", share=world["top"][0]["value"])))
    search = sources.get("App Store search", 0)
    if search >= 0.5:
        found.append(("search", t["why_search"].format(share=fmt_pct(search * 100))))
    top_month = max((m["share"] for m in months), default=1.0)
    if len(months) >= 6 and top_month <= 0.2:
        found.append(("steady", t["why_steady"].format(share=fmt_pct(top_month * 100))))
    if not found and launched:
        date = fmt_day(A.day(launched), lang, year=True)
        found.append(("newcomer", t["why_newcomer_world"].format(date=date, count=world["count"])
                      if world and world["count"] >= 10 else t["why_newcomer"].format(date=date)))
    return found


def month_shares(series: Dict[str, float], days: List[dt.date]) -> List[dict]:
    """Each calendar month of the period, in order: {"year", "month", "share" of the period's downloads, "days" of
    the period in it, "whole" when the period covers the whole month}. Empty when there is no download."""
    by: Dict[Tuple[int, int], List[float]] = {}
    for x in days:
        cell = by.setdefault((x.year, x.month), [0.0, 0])
        cell[0] += series.get(x.isoformat(), 0)
        cell[1] += 1
    total = sum(v[0] for v in by.values())
    if not total:
        return []
    return [{"year": y, "month": m, "share": v[0] / total, "days": v[1],
             "whole": v[1] == calendar.monthrange(y, m)[1]} for (y, m), v in sorted(by.items())]


def takeoff(months: List[dict], min_share: float = 0.4, quiet_max: float = 0.2) -> Optional[dict]:
    """The best month and the months the app waited before it ({"month", "quiet", "share"}), when that month holds
    at least `min_share` of the period and the months before it, together, less than `quiet_max`. Two quiet months
    at least; a month with fewer than 15 days in the period (a launch on the 31st) is not counted as one."""
    if len(months) < 3:
        return None
    best = max(months, key=lambda m: (m["share"], m["year"], m["month"]))
    if best["share"] < min_share:
        return None
    before = months[:months.index(best)]
    quiet = len([m for m in before if m["days"] >= 15])
    share = sum(m["share"] for m in before)
    if quiet < 2 or share >= quiet_max:
        return None
    return {"month": best, "quiet": quiet, "share": share}


def faster(months: List[dict], best: dict) -> Optional[dict]:
    """The last month, when it is not over yet, has at least 5 days and brings more downloads per day than the best
    month did: {"month", "share", "days"}."""
    last = months[-1] if months else None
    if not last or last is best or last["whole"] or last["days"] < 5:
        return None
    if last["share"] / last["days"] <= best["share"] / best["days"]:
        return None
    return {"month": last["month"], "share": last["share"], "days": last["days"]}


def biggest_day(series: Dict[str, float], days: List[dt.date]) -> Optional[Tuple[dt.date, float, float]]:
    """(the day with the most downloads, its share of the period, how many average days of the period it is worth),
    when the period has 14 days or more and that day is worth 3 average days or more; ties go to the earlier day."""
    total = sum(series.get(x.isoformat(), 0) for x in days)
    if not total or len(days) < 14:
        return None
    best = max(days, key=lambda x: (series.get(x.isoformat(), 0), -x.toordinal()))
    share = series.get(best.isoformat(), 0) / total
    times = share * len(days)
    return (best, share, times) if times >= 3 else None


def store_rating(ratings: Optional[Dict[str, object]], min_count: int = 5,
                 min_average: float = 4.0) -> Optional[Tuple[float, int, int]]:
    """(average rating over every storefront, weighted by its number of ratings; number of ratings; storefronts)
    from a ranks snapshot ({"fr": [7, 4.86], ...}), when there are `min_count` ratings or more and the average is
    `min_average` or more: a story shows what is worth sharing, the audit shows the rest."""
    pairs = [(int(v[0]), float(v[1])) for v in (ratings or {}).values()
             if isinstance(v, (list, tuple)) and len(v) == 2 and v[0]]
    count = sum(c for c, _ in pairs)
    if count < min_count:
        return None
    average = sum(c * a for c, a in pairs) / count
    return (average, count, len(pairs)) if average >= min_average else None


# ISO 3166 alpha-3 (App Store review territories) to alpha-2 (what the page names with Intl.DisplayNames)
ALPHA2 = dict(pair.split(":") for pair in (
    "USA:US GBR:GB CAN:CA AUS:AU NZL:NZ IRL:IE FRA:FR BEL:BE CHE:CH LUX:LU DEU:DE AUT:AT ITA:IT ESP:ES PRT:PT "
    "BRA:BR MEX:MX ARG:AR CHL:CL COL:CO PER:PE URY:UY ECU:EC VEN:VE CRI:CR PAN:PA DOM:DO GTM:GT BOL:BO PRY:PY "
    "NLD:NL SWE:SE NOR:NO DNK:DK FIN:FI ISL:IS POL:PL CZE:CZ SVK:SK HUN:HU ROU:RO BGR:BG GRC:GR CYP:CY MLT:MT "
    "HRV:HR SVN:SI SRB:RS EST:EE LVA:LV LTU:LT TUR:TR RUS:RU UKR:UA KAZ:KZ ISR:IL ARE:AE SAU:SA QAT:QA KWT:KW "
    "EGY:EG MAR:MA TUN:TN DZA:DZ ZAF:ZA NGA:NG KEN:KE IND:IN PAK:PK CHN:CN HKG:HK TWN:TW JPN:JP KOR:KR SGP:SG "
    "MYS:MY THA:TH VNM:VN PHL:PH IDN:ID").split())
LANG_TERRITORIES = {"fr": {"FRA", "BEL", "CHE", "LUX", "CAN", "MCO"},
                    "en": {"USA", "GBR", "AUS", "NZL", "IRL", "CAN", "SGP", "ZAF"}}


def is_dense(text: str) -> bool:
    """True for text written without spaces between words: Chinese, Japanese (kana and ideographs)."""
    return any("\u3040" <= c <= "\u30ff" or "\u3400" <= c <= "\u9fff" or "\uf900" <= c <= "\ufaff" for c in text)


def pick_quote(reviews: List[dict], start: dt.date, end: dt.date, lang: str) -> Optional[dict]:
    """A short five-star review title from the period, to quote: 12 to 48 characters, 2 to 8 words, not shouted.
    Reviews from a storefront that speaks the story's language come first, then titles of three words or more (a
    phrase says more than "Great app"), then the most recent.
    {"text", "country" (alpha-2, or "")}."""
    found = []
    for r in reviews:
        title = " ".join(str(r.get("title") or "").split()).strip("\"'“”«» ")
        date = str(r.get("date") or "")[:10]
        dense = is_dense(title)       # Chinese, Japanese: no spaces between words, more said per character
        words = len(title) // 3 if dense else len(title.split())
        if r.get("rating") != 5 or not ((5 if dense else 12) <= len(title) <= (24 if dense else 48)) \
                or not (2 <= words <= 8):
            continue
        letters = [c for c in title if c.isalpha()]
        if not letters or sum(c.isupper() for c in letters) > len(letters) / 2:
            continue
        try:
            if not (start <= A.day(date) <= end):
                continue
        except ValueError:
            continue
        territory = str(r.get("territory") or "").upper()
        found.append((territory in LANG_TERRITORIES.get(lang, ()), words >= 3, date, title,
                      ALPHA2.get(territory, "")))
    if not found:
        return None
    *_, text, country = max(found)
    return {"text": text, "country": country}


def fmt_duration(minutes: float) -> str:
    """'17 min', or seconds under a minute: '45 s'."""
    return f"{round(minutes * 60)} s" if minutes < 1 else f"{round(minutes)} min"


# ---------------------------------------------------------------- text helpers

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


def text_width(text: str, size: float, em: float = 0.6) -> float:
    """A rough width for SVG text: `em` per character, a full em for Chinese, Japanese and Korean ones."""
    return sum(1.0 if unicodedata.east_asian_width(c) in "WF" else em for c in text) * size


def clip_width(text: str, size: float, width: float, em: float = 0.6) -> str:
    """`text`, cut with an ellipsis where it would pass `width`."""
    if text_width(text, size, em) <= width:
        return text
    while text and text_width(text + "…", size, em) > width:
        text = text[:-1]
    # never end on half an emoji, a flag or a letter's accent
    while text and (unicodedata.category(text[-1]) in ("Mn", "Me", "Cf") or text[-1] == "\ufe0f"
                    or 0x1F1E6 <= ord(text[-1]) <= 0x1F1FF or 0x1F3FB <= ord(text[-1]) <= 0x1F3FF):
        text = text[:-1]
    return text.rstrip() + "…"


def date_line(card: dict) -> str:
    if not card.get("end"):
        return ""
    t = TEXT.get(card["lang"], TEXT["en"])
    text = fmt_range(A.day(card["start"]), A.day(card["end"]), card["lang"])
    sep = " · "        # the dot stays with the words before it when the line wraps
    if card.get("since_launch") and card.get("kind") != "all":
        text += sep + t["since_launch"]
    elif card.get("since"):
        text += sep + t["since"].format(date=fmt_day(A.day(card["since"]), card["lang"]))
    if card.get("partial"):
        text += sep + t["so_far"]
    return text


def sources_window_text(card: dict) -> str:
    window = card.get("sources_window") or [card["start"], card["end"]]
    return fmt_range(A.day(window[0]), A.day(window[1]), card["lang"])


# ---------------------------------------------------------------- the static card (SVG, 1080x1350)

def _text(x, y, size, weight, text, fill=INK, anchor="start", spacing=0.0) -> str:
    extra = f' letter-spacing="{spacing * size:.1f}"' if spacing else ""
    end = ' text-anchor="end"' if anchor == "end" else ""
    return (f'<text x="{x}" y="{y:.0f}" font-size="{size}" font-weight="{weight}" fill="{fill}"{extra}{end}>'
            f'{escape(text)}</text>')


def _value(x, y, size, value: str, fill=INK) -> str:
    """'54 %' as a large number with a raised, smaller % sign; any other value as plain text."""
    number, _, sign = value.partition(" %")
    if not _ or not number:
        return _text(x, y, size, 800, value, fill, spacing=-0.035)
    small = int(size * (0.5 if size >= 160 else 0.56 if size >= 100 else 0.8))
    lift = (size - small) * 0.7 if size >= 100 else 0
    return (f'<text x="{x}" y="{y:.0f}" font-size="{size}" font-weight="800" fill="{fill}" '
            f'letter-spacing="{-0.035 * size:.1f}">{escape(number)}<tspan font-size="{small}" dx="{size * 0.05:.0f}" '
            f'dy="{-lift:.0f}" letter-spacing="0">%</tspan></text>')


def svg(card: dict, accent: str = ACCENT) -> str:
    """The card without animation: the last frame of the animated card, drawn with SVG text (used when no browser
    can render the animation, and as a vector copy)."""
    t = TEXT.get(card["lang"], TEXT["en"])
    x, inner = 80, W - 160
    head = card.get("headline")
    field = 650 if head else 600
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'font-family="{FONT}">', f'<rect width="{W}" height="{H}" fill="{BG}"/>',
           f'<rect width="{W}" height="{field}" fill="{accent}"/>']
    add = out.append
    kicker = (card.get("kicker") or t["kicker_days"].format(days=card["days"])).replace(" · ", " ")
    # the app on the left, the period on the right, never running into each other
    room = inner - text_width(kicker.upper(), 24, 0.72) - 40
    add(_text(x, 96, 24, 700, clip_width(card["app"].upper(), 24, room, 0.72), spacing=0.12))
    add(_text(W - x, 96, 24, 700, kicker.upper(), anchor="end", spacing=0.12))
    if head:
        size = 300
        while size > 120 and len(head["value"]) * size * 0.62 > inner:
            size -= 10
        y = 190 + size * 0.73
        add(_value(x - size * 0.03, y, size, head["value"]))
        y += 84
        size = 46 if len(wrap(head["text"], 46, inner, em=0.5)) <= 2 else 38
        for i, line in enumerate(wrap(head["text"], size, inner, em=0.5)[:3]):
            add(_text(x, y + i * size * 1.2, size, 700, line, spacing=-0.01))
        if head.get("name"):
            label = head["label"] + (" : " if card["lang"] == "fr" else ": ")
            add(f'<text x="{x}" y="{field - 52}" font-size="30" font-weight="600" fill="{INK}" fill-opacity=".72">'
                f'{escape(label)}<tspan font-weight="800" fill-opacity="1">{escape(head["name"])}</tspan></text>')
    else:
        title, size = card.get("title") or "", 150
        while size > 60 and text_width(title, size, 0.56) > inner:
            size -= 5
        add(_text(x, field - 150, size, 800, title, spacing=-0.04))
        add(_text(x, field - 70, 30, 500, date_line(card)))
    y = field + 24
    for tile in card["tiles"][:3]:
        add(f'<rect x="{x}" y="{y}" width="{inner}" height="2" fill="{INK}" fill-opacity=".18"/>')
        add(_value(x - 2, y + 82, 76, tile["value"]))
        label = tile["label"][:1].upper() + tile["label"][1:]
        lines = wrap(label.replace(" %", " %"), 32, inner - 330)[:2]
        for i, line in enumerate(lines):
            add(_text(x + 330, (y + 72 if len(lines) == 1 else y + 54) + i * 40, 32, 500, line))
        y += 112
    add(f'<rect x="{x}" y="{y}" width="{inner}" height="2" fill="{INK}" fill-opacity=".18"/>')
    sources = card["sources"][:5]
    if sources:
        y += 62
        add(_text(x, y, 24, 600, clip(f"{t['sources']} · {sources_window_text(card)}", 70), MUTED))
        y += 28
        shades = [accent, INK, "#888888", "#bdbdbd", "#dedede"]
        bx = float(x)
        for i, s in enumerate(sources):
            w = s["share"] * inner
            add(f'<rect x="{bx:.1f}" y="{y}" width="{max(2.0, w - 3):.1f}" height="26" fill="{shades[min(i, 4)]}"/>')
            bx += w
        y += 66
        for i, s in enumerate(sources[:4]):
            cx, cy = x + (i % 2) * (inner // 2 + 20), y + (i // 2) * 44
            add(f'<rect x="{cx}" y="{cy - 18}" width="18" height="18" fill="{shades[min(i, 4)]}"/>')
            add(_text(cx + 32, cy, 26, 500, t["short_" + s["key"]]))
            add(_text(cx + inner // 2 - 20, cy, 26, 700, fmt_pct(s["share"] * 100).replace(" ", " "),
                      anchor="end"))
    footer = t["footer_abs"] if card["absolute"] else t["footer"]
    one_line = (len(footer) * 22 * 0.45 + len(REPO) * 22 * 0.5 + 40) <= inner
    add(_text(x, H - (64 if one_line else 96), 22, 500, footer, MUTED))
    add(_text(W - x if one_line else x, H - 64, 22, 700, REPO, anchor="end" if one_line else "start"))
    add("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------- PNG of the static card

def png_size(path: str) -> Optional[Tuple[int, int]]:
    try:
        with open(path, "rb") as f:
            head = f.read(24)
    except OSError:
        return None
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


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


# ---------------------------------------------------------------- files

def write(cfg, app, days: int = 30, absolute: bool = False, lang: str = "en", out_dir: Optional[str] = None,
          png: bool = True, period: str = "days", week: Optional[str] = None, month: Optional[str] = None,
          year: Optional[int] = None, with_story: bool = False, video: bool = True,
          accent: Optional[str] = None, export=None, icon: Optional[str] = None) -> Dict[str, object]:
    """Write the card (and the story) to <out_dir>/wrapped-<period>[-<lang>]: .html (animated, plays in a browser),
    .svg (static), .png and .mp4. `png=False` writes the pages only; `video=False` skips the MP4 files.
    `icon`: a PNG or JPEG to show instead of the App Store icon saved by `fetch`."""
    from . import motion as MO           # motion builds on this module
    card = card_data(cfg, app, days, absolute, lang, period=period, week=week, month=month, year=year)
    if icon:
        card["icon"] = os.path.expanduser(icon)
    paths: Dict[str, object] = {"svg": None, "html": None, "png": None, "png_method": None, "mp4": None,
                                "mp4_audio": None,
                                "story": None, "export_error": None, "card": card}
    if not card.get("end") or card.get("error"):
        return paths
    accent = accent if accent and MO.HEX.fullmatch(accent) else ACCENT
    folder = ensure_dir(out_dir or os.path.join(cfg.app_dir(app.app_id), "wrapped"))
    stem = os.path.join(folder, f"wrapped-{card['slug']}" + ("" if lang == "en" else f"-{lang}"))
    with open(stem + ".svg", "w", encoding="utf-8") as f:
        f.write(svg(card, accent))
    film = MO.film_data(card, "card", accent)
    with open(stem + ".html", "w", encoding="utf-8") as f:
        f.write(MO.page(card, film))
    paths.update({"svg": stem + ".svg", "html": stem + ".html"})
    jobs = [{"html": stem + ".html", "pngs": [stem + ".png"], "mp4": stem + ".mp4", "size": (W, H)}]
    if with_story:
        story = MO.film_data(card, "story", accent)
        with open(stem + "-story.html", "w", encoding="utf-8") as f:
            f.write(MO.page(card, story))
        n = MO.scene_count(story)
        jobs.append({"html": stem + "-story.html", "pngs": [f"{stem}-story-{i}.png" for i in range(1, n + 1)],
                     "mp4": stem + "-story.mp4", "size": (SW, SH)})
        paths["story"] = {"html": stem + "-story.html", "scenes": n, "pngs": [], "mp4": None, "mp4_audio": None}
    if png:
        result = (export or MO.export)(jobs, video=video)
        paths["export_error"] = result.get("error")
        first = jobs[0]
        if first.get("made_pngs"):
            paths["png"], paths["png_method"] = first["made_pngs"][0], "headless browser"
        paths["mp4"] = first.get("made_mp4")
        paths["mp4_audio"] = first.get("audio")
        if with_story:
            paths["story"]["pngs"] = jobs[1].get("made_pngs", [])
            paths["story"]["mp4"] = jobs[1].get("made_mp4")
            paths["story"]["mp4_audio"] = jobs[1].get("audio")
        if not paths["png"]:
            method = render_png(stem + ".svg", stem + ".png")
            if method:
                paths["png"], paths["png_method"] = stem + ".png", method + " (static card)"
    return paths
