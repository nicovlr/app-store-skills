"""A shareable "Wrapped" card (SVG, HTML and PNG 1080x1350) built from the local data.

Percentages, indices and shares only by default, so a developer can post it without revealing volumes.
`absolute=True` adds the counts. The PNG is rendered by a headless Chrome / Chromium / Edge / Brave when one
is installed (exact 1080x1350), else by macOS Quick Look; otherwise the HTML page has a "Save PNG" button.
"""
from __future__ import annotations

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

W, H = 1080, 1350
REPO = "github.com/nicovlr/app-store-skills"
ACCENT = "#0a66d8"
INK, MUTED, LINE, BG, CARD = "#1d1d1f", "#6e6e73", "#d2d2d7", "#f5f5f7", "#ffffff"
FONT = "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'Helvetica Neue', Helvetica, Arial, sans-serif"

TEXT = {
    "en": {
        "kicker": "APP STORE WRAPPED · LAST {days} DAYS",
        "referrer_head": "of new users came from links in other apps.",
        "referrer_sub": "Top referrer named by Apple: {name}.",
        "search_head": "of new users found it by searching the App Store.",
        "growth_head": "first-time downloads vs the {days} days before.",
        "downloads": "new downloads vs the {days} days before",
        "return1": "come back the next day",
        "return7": "still open it on day\u00a07",
        "countries": "of downloads from {list}",
        "sources": "Where new users come from",
        "curve": "First-time downloads, 7-day average, last {days} days (peak = 100)",
        "footer": "Percentages only · official App Store Connect data",
        "footer_abs": "Official App Store Connect data",
        "made": "Made with app-store-skills · " + REPO,
        "search": "App Store search", "browse": "App Store browse (Today, charts)",
        "referrer": "Links in other apps", "web": "Links on websites", "other": "Other",
        "top": "top: {name}", "new": "new",
    },
    "fr": {
        "kicker": "APP STORE WRAPPED · {days} DERNIERS JOURS",
        "referrer_head": "des nouveaux utilisateurs viennent d'un lien dans une autre app.",
        "referrer_sub": "Première app nommée par Apple : {name}.",
        "search_head": "des nouveaux utilisateurs l'ont trouvée en cherchant sur l'App Store.",
        "growth_head": "de premiers téléchargements par rapport aux {days} jours d'avant.",
        "downloads": "de téléchargements vs les {days} j d'avant",
        "return1": "reviennent le lendemain",
        "return7": "l'ouvrent encore à J7",
        "countries": "des téléchargements : {list}",
        "sources": "D'où viennent les nouveaux utilisateurs",
        "curve": "Premiers téléchargements, moyenne sur 7 jours, {days} derniers jours (pic = 100)",
        "footer": "Pourcentages seulement · données officielles App Store Connect",
        "footer_abs": "Données officielles App Store Connect",
        "made": "Fait avec app-store-skills · " + REPO,
        "search": "Recherche App Store", "browse": "Navigation App Store (Aujourd'hui, tops)",
        "referrer": "Liens dans d'autres apps", "web": "Liens sur des sites", "other": "Autre",
        "top": "1re : {name}", "new": "nouveau",
    },
}

SOURCE_KEY = {"App Store search": "search", "App Store browse": "browse", "App referrer": "referrer",
              "Web referrer": "web"}


# ---------------------------------------------------------------- data

def trailing_mean(values: List[float], size: int = 7) -> List[float]:
    out = []
    for i in range(len(values)):
        part = values[max(0, i - size + 1):i + 1]
        out.append(sum(part) / len(part))
    return out


def index_to_peak(values: List[float]) -> List[float]:
    peak = max(values) if values else 0
    return [v / peak * 100 if peak else 0 for v in values]


def fmt_pct(value: Optional[float], signed: bool = False) -> str:
    if value is None:
        return "—"
    text = f"{value:+.0f} %" if signed else f"{value:.0f} %"
    return text.replace("-", "−")


def card_data(cfg, app, days: int = 30, absolute: bool = False, lang: str = "en", curve_days: int = 60) -> dict:
    """Everything the card shows, computed from files already on disk."""
    t = TEXT.get(lang, TEXT["en"])
    d = AppData(cfg, app)
    card = {"app": d.name, "days": days, "absolute": absolute, "lang": lang, "tiles": [], "sources": [],
            "curve": [], "headline": None}

    # downloads per day: Sales (Pacific, complete history) when available, else Analytics (UTC)
    kinds = A.sales_by_kind(d.sales_rows)
    if d.sales_days:
        series, have, clock = kinds["download"], d.sales_days, "Pacific"
        last = A.day(d.sales_days[-1])
    else:
        series = A.total_series(d.by_source)
        have, clock = sorted(series), "UTC"
        last = A.day(max(series)) if series else None
    card["clock"] = clock
    if last is None:
        return card
    card["end"] = last.isoformat()
    card["start"] = (last - dt.timedelta(days=days - 1)).isoformat()
    now = A.window(series, last, days)
    prev_end = last - dt.timedelta(days=days)
    change = None
    if A.covered(have, prev_end, days):
        before = A.window(series, prev_end, days)
        change = A.pct_change(now, before)
        card["downloads"] = {"now": now, "before": before, "change": change}
    span = A.days_between(last - dt.timedelta(days=curve_days - 1), last)
    first_have = A.day(min(have)) if have else last
    span = [x for x in span if x >= first_have]
    card["curve_days"] = len(span)
    card["curve"] = [round(v, 1) for v in index_to_peak(trailing_mean([series.get(x.isoformat(), 0) for x in span]))]

    # sources (Analytics, UTC) over the same number of days
    summary = d.referrers(days)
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
            card["headline"] = {"value": fmt_pct(change, signed=True), "text": t["growth_head"].format(days=days), "sub": ""}
        elif search >= 0.3:
            card["headline"] = {"value": fmt_pct(search * 100), "text": t["search_head"], "sub": ""}
    if card["headline"] is None and change is not None:
        card["headline"] = {"value": fmt_pct(change, signed=True), "text": t["growth_head"].format(days=days), "sub": ""}

    # tiles: downloads change, next-day and day-7 return (only with enough devices), top countries
    if change is not None:
        card["tiles"].append({"value": fmt_pct(change, signed=True), "label": t["downloads"].format(days=days)})
    usage = A.usage_window(d.sessions, d.installs, cfg.provisional_days, cfg.cohort_days)
    if usage:
        _, u_start, u_last, _ = usage
        ret = A.retention(d.sessions, d.installs, u_start, u_last, (1, 7))
        for n, key in ((1, "return1"), (7, "return7")):
            k, base = ret[n]
            if base >= cfg.min_sample:
                card["tiles"].append({"value": fmt_pct(k / base * 100), "label": t[key]})
    if d.sales_rows:
        countries = A.sales_breakdown(d.sales_rows, "Country Code", last - dt.timedelta(days=days - 1), last)
        total = sum(countries.values())
        if total and len(card["tiles"]) < 3:
            top = countries.most_common(3)
            share = sum(n for _, n in top) / total
            card["tiles"].append({"value": fmt_pct(share * 100),
                                  "label": t["countries"].format(list=", ".join(c for c, _ in top))})
    card["tiles"] = card["tiles"][:3]
    return card


# ---------------------------------------------------------------- drawing

def wrap(text: str, size: int, width: int) -> List[str]:
    """Greedy line wrap using an average glyph width of 0.53 em (system UI font)."""
    limit = max(8, int(width / (size * 0.53)))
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


def date_range(card: dict) -> str:
    if not card.get("end"):
        return ""
    start, end = A.day(card["start"]), A.day(card["end"])
    if card["lang"] == "fr":
        months = "janv. févr. mars avr. mai juin juil. août sept. oct. nov. déc.".split()
        return f"{start.day} {months[start.month - 1]} – {end.day} {months[end.month - 1]} {end.year}"
    return f"{start.strftime('%b')} {start.day} – {end.strftime('%b')} {end.day}, {end.year}"


def svg(card: dict) -> str:
    """1080x1350 card. Layout from top to bottom: title, headline, up to 4 tiles, sources, curve, footer.
    The curve is dropped when there is no room left for it."""
    t = TEXT.get(card["lang"], TEXT["en"])
    out: List[str] = []
    add = out.append
    add(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}">')
    add(f'<rect width="{W}" height="{H}" fill="{BG}"/>')
    x, inner = 80, W - 160
    add(f'<text x="{x}" y="100" font-size="24" font-weight="600" letter-spacing="3" fill="{MUTED}">'
        f'{escape(t["kicker"].format(days=card["days"]))}</text>')
    add(f'<text x="{x}" y="172" font-size="62" font-weight="700" fill="{INK}">{escape(clip(card["app"], 27))}</text>')
    add(f'<text x="{x}" y="218" font-size="28" fill="{MUTED}">{escape(date_range(card))}</text>')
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

    sources = card["sources"]
    if sources:
        title = t["sources"]
        window = card.get("sources_window")
        if window and window[0] != card.get("start"):
            title += f" ({date_range(dict(card, start=window[0], end=window[1]))})"
        add(f'<text x="{x}" y="{y + 40}" font-size="28" font-weight="600" fill="{INK}">{escape(title)}</text>')
        y += 58
        shades = [1.0, 0.5, 0.26, 0.13, 0.07]
        bx = float(x)
        add(f'<clipPath id="bar"><rect x="{x}" y="{y}" width="{inner}" height="24" rx="12"/></clipPath>')
        add('<g clip-path="url(#bar)">')
        for i, s in enumerate(sources):
            w = max(3.0, s["share"] * inner)
            add(f'<rect x="{bx:.1f}" y="{y}" width="{w + 0.5:.1f}" height="24" fill="{ACCENT}" '
                f'fill-opacity="{shades[min(i, 4)]}"/>')
            bx += w
        add("</g>")
        y += 24
        for i, s in enumerate(sources[:4]):
            cy = y + 46 + i * 40
            value = fmt_pct(s["share"] * 100) + (f' · {s["count"]}' if card["absolute"] and "count" in s else "")
            add(f'<circle cx="{x + 9}" cy="{cy - 9}" r="9" fill="{ACCENT}" fill-opacity="{shades[min(i, 4)]}"/>')
            add(f'<text x="{x + 30}" y="{cy}" font-size="25" fill="{INK}">{escape(clip(s["label"], 62))}</text>')
            add(f'<text x="{x + inner}" y="{cy}" font-size="25" font-weight="700" fill="{INK}" '
                f'text-anchor="end">{escape(value)}</text>')
        y += 46 + (min(len(sources), 4) - 1) * 40

    curve = card["curve"]
    footer_top = H - 96
    if len(curve) >= 7 and footer_top - y >= 150:
        add(f'<text x="{x}" y="{y + 44}" font-size="22" fill="{MUTED}">'
            f'{escape(t["curve"].format(days=card.get("curve_days", len(curve))))}</text>')
        top = y + 62
        ch = footer_top - 28 - top
        pts = [(x + i * inner / (len(curve) - 1), top + ch - v / 100 * ch) for i, v in enumerate(curve)]
        line = " ".join(f"{px:.1f},{py:.1f}" for px, py in pts)
        add(f'<line x1="{x}" y1="{top + ch}" x2="{x + inner}" y2="{top + ch}" stroke="{LINE}" stroke-width="2"/>')
        add(f'<polygon points="{x},{top + ch} {line} {x + inner},{top + ch}" fill="{ACCENT}" fill-opacity="0.10"/>')
        add(f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="5" stroke-linejoin="round" '
            f'stroke-linecap="round"/>')
        lx, ly = pts[-1]
        add(f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="8" fill="{ACCENT}"/>')

    add(f'<text x="{x}" y="{H - 66}" font-size="22" fill="{MUTED}">'
        f'{escape(t["footer_abs"] if card["absolute"] else t["footer"])}</text>')
    add(f'<text x="{x}" y="{H - 34}" font-size="22" font-weight="600" fill="{INK}">{escape(t["made"])}</text>')
    add("</svg>")
    return "\n".join(out)


def html(card: dict, svg_text: str) -> str:
    title = escape(f"{card['app']} · App Store Wrapped")
    return f"""<!doctype html>
<html lang="{card['lang']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
  :root {{ color-scheme: light; }}
  body {{ margin: 0; background: {BG}; font-family: {FONT}; color: {INK}; }}
  main {{ max-width: 540px; margin: 0 auto; padding: 24px 16px 48px; }}
  .card svg {{ width: 100%; height: auto; display: block; border-radius: 24px; box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
  .row {{ display: flex; gap: 12px; margin-top: 16px; align-items: center; flex-wrap: wrap; }}
  button {{ font: inherit; font-weight: 600; border: 0; border-radius: 999px; padding: 10px 18px;
           background: {ACCENT}; color: #fff; cursor: pointer; }}
  p {{ color: {MUTED}; font-size: 14px; line-height: 1.5; }}
</style>
</head>
<body>
<main>
  <div class="card" id="card">{svg_text}</div>
  <div class="row"><button id="save">Save PNG (1080×1350)</button></div>
  <p>Built locally from your App Store Connect data. Nothing was uploaded. Share it with #buildinpublic.</p>
</main>
<script>
document.getElementById('save').addEventListener('click', function () {{
  var svg = document.querySelector('#card svg');
  var data = new XMLSerializer().serializeToString(svg);
  var img = new Image();
  img.onload = function () {{
    var canvas = document.createElement('canvas');
    canvas.width = {W}; canvas.height = {H};
    canvas.getContext('2d').drawImage(img, 0, 0, {W}, {H});
    canvas.toBlob(function (blob) {{
      var a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = 'app-store-wrapped.png';
      a.click();
    }}, 'image/png');
  }};
  img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(data);
}});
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


def render_png(svg_path: str, png_path: str, run=subprocess.run) -> Optional[str]:
    """Render the SVG to a 1080x1350 PNG. Returns the method used, or None."""
    browser = find_browser()
    if browser:
        profile = tempfile.mkdtemp(prefix="wrapped-chrome-")
        try:
            run([browser, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                 "--no-default-browser-check", f"--user-data-dir={profile}", "--force-device-scale-factor=1",
                 f"--window-size={W},{H}", f"--screenshot={png_path}", "file://" + os.path.abspath(svg_path)],
                capture_output=True, timeout=90)
        except (OSError, subprocess.TimeoutExpired):
            pass
        finally:
            shutil.rmtree(profile, ignore_errors=True)
        if png_size(png_path) == (W, H):
            return "headless browser"
    if shutil.which("qlmanage"):
        folder = tempfile.mkdtemp(prefix="wrapped-ql-")
        try:
            run(["qlmanage", "-t", "-s", str(H), "-o", folder, svg_path], capture_output=True, timeout=60)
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
          png: bool = True, today: Optional[str] = None) -> Dict[str, Optional[str]]:
    card = card_data(cfg, app, days, absolute, lang)
    folder = ensure_dir(out_dir or os.path.join(cfg.app_dir(app.app_id), "wrapped"))
    stem = os.path.join(folder, (today or dt.date.today().isoformat()) + ("" if lang == "en" else f"-{lang}"))
    svg_text = svg(card)
    paths = {"svg": stem + ".svg", "html": stem + ".html", "png": None, "png_method": None}
    with open(paths["svg"], "w", encoding="utf-8") as f:
        f.write(svg_text)
    with open(paths["html"], "w", encoding="utf-8") as f:
        f.write(html(card, svg_text))
    if png:
        method = render_png(paths["svg"], stem + ".png")
        if method:
            paths["png"], paths["png_method"] = stem + ".png", method
    paths["card"] = card
    return paths
