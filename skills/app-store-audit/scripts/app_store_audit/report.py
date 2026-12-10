"""Markdown report and chart data, built only from files already in the local data folder (no network)."""
from __future__ import annotations

import datetime as dt
import glob
import json
import os
import re
from collections import Counter
from typing import List, Optional, Tuple

from . import analysis as A
from . import referrers as R
from .fetch import DataError, ensure_dir, read_json

SOURCE_HINT = {
    "App Store search": "searched the App Store",
    "App Store browse": "Today, charts, categories",
    "App referrer": "a link inside another app",
    "Web referrer": "a link on a website",
    "Unavailable": "unknown",
}


# ---------------------------------------------------------------- formatting

def fmt_change(now: int, before: int) -> str:
    change = A.pct_change(now, before)
    return "—" if change is None else f"{change:+.0f} %"


def fmt_rate(pair: Optional[Tuple[int, int]], min_sample: int) -> str:
    if not pair or not pair[1]:
        return "—"
    k, n = pair
    if n < min_sample:
        return f"too few ({k}/{n})"
    return f"{k / n * 100:.0f} % ({k}/{n})"


def fmt_minutes(value: Optional[Tuple[Optional[float], int]], min_sample: int) -> str:
    if not value or value[0] is None:
        return "—"
    median, n = value
    if n < min_sample:
        return f"too few (n={n})"
    return f"{fmt_min(median)} min (n={n})"


def fmt_min(minutes: float) -> str:
    return f"{minutes:.1f}" if minutes < 10 else f"{minutes:.0f}"


def short(date: dt.date) -> str:
    return date.strftime("%m-%d")


def clip(text: Optional[str], limit: int = 280) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


# ---------------------------------------------------------------- data loading

class AppData:
    def __init__(self, cfg, app):
        self.cfg, self.app = cfg, app
        self.dir = cfg.app_dir(app.app_id)
        sales_rows, self.sales_days = A.load_sales(cfg.sales_dir()) if cfg.vendor_number else ([], [])
        self.sales_rows = A.app_sales_rows(sales_rows, app.app_id)
        base = os.path.join(self.dir, "analytics")
        self.downloads, _ = A.latest_by_date(os.path.join(base, "downloads"), app.app_id)
        self.sessions, self.session_revisions = A.latest_by_date(os.path.join(base, "sessions"), app.app_id)
        self.installs, _ = A.latest_by_date(os.path.join(base, "installs"), app.app_id)
        self.crashes, _ = A.latest_by_date(os.path.join(base, "crashes"), app.app_id)
        self.crash_folder = os.path.isdir(os.path.join(base, "crashes"))
        self.downloads_detailed, _ = A.latest_by_date(os.path.join(base, "downloads-detailed"), app.app_id)
        self.discovery_detailed, _ = A.latest_by_date(os.path.join(base, "discovery-detailed"), app.app_id)
        try:                  # a cache of app names: a broken one is rebuilt by the next lookup
            self.bundle_names = read_json(os.path.join(cfg.data_dir, "_lookup", "bundles.json"), {}) or {}
        except DataError:
            self.bundle_names = {}
        self.by_source = A.downloads_by_source(self.downloads)
        self.info = read_json(os.path.join(self.dir, "app.json"), {}) or {}
        reviews = read_json(os.path.join(self.dir, "reviews.json"))
        self.reviews = [r for r in reviews if isinstance(r, dict)] if isinstance(reviews, list) else None
        self.versions = read_json(os.path.join(self.dir, "versions.json"))
        self.ranks = self._snapshots()
        # first release date, from the public lookup saved with the ranks (None until `fetch` has run)
        self.released = next((snap.get("released") for _, snap in reversed(self.ranks)
                              if isinstance(snap, dict) and snap.get("released")), None)
        # the App Store icon, saved by `fetch` with the ranks (None until then)
        self.icon = next((p for p in (os.path.join(self.dir, "icon.png"), os.path.join(self.dir, "icon.jpg"))
                          if os.path.exists(p)), None)
        # its first App Store screenshots, saved with the icon (none until then)
        self.shots = sorted((p for p in glob.glob(os.path.join(self.dir, "shot-*.*"))
                             if re.fullmatch(r"shot-\d+\.(png|jpg)", os.path.basename(p))),
                            key=lambda p: int(re.findall(r"\d+", os.path.basename(p))[0]))

    def _snapshots(self) -> List[Tuple[str, dict]]:
        folder = os.path.join(self.dir, "ranks")
        if not os.path.isdir(folder):
            return []
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json") and n[:4].isdigit())
        snaps = []
        for name in names:
            try:
                snaps.append((name[:10], read_json(os.path.join(folder, name))))
            except DataError:     # a snapshot cut short: the others still say where the app ranks
                continue
        return [(day, snap) for day, snap in snaps if isinstance(snap, dict)]

    def referrers(self, days: int = 30, end: Optional[dt.date] = None) -> Optional[dict]:
        if not self.by_source:
            return None
        return R.summarize(self.by_source, self.downloads_detailed, self.discovery_detailed,
                           end or A.day(max(self.by_source)), days, self.bundle_names)

    @property
    def name(self) -> str:
        return self.app.name or self.info.get("name") or self.app.app_id


# ---------------------------------------------------------------- sections

def section_sales(d: AppData, notes: List[str]) -> List[str]:
    if not d.sales_days:
        notes.append("No Sales report on disk (no vendor number, a key without the Sales/Admin role, or `fetch` not run): "
                     "download totals below come from Analytics (UTC days) instead.")
        return section_downloads_from_analytics(d)
    kinds = A.sales_by_kind(d.sales_rows)
    last = A.day(d.sales_days[-1])
    first_fetched = d.sales_days[0]

    def row(label, kind, length, compare=True):
        now = A.window(kinds[kind], last, length)
        prev_end = last - dt.timedelta(days=length)
        if compare and A.covered(d.sales_days, prev_end, length):
            prev = A.window(kinds[kind], prev_end, length)
            return f"| {label} | {now} | {prev} | {fmt_change(now, prev)} |"
        return f"| {label} | {now} | {'—' if compare else ''} | |"

    lines = ["## Downloads (Sales reports, Pacific-time days)", "",
             f"Data up to **{last}** (Pacific). First-time downloads only (Product Type 1, 1F, 1T); "
             "redownloads and updates are separate.", "",
             "| | Period | Previous period | Change |", "|---|---:|---:|---:|",
             row("First-time downloads, last 7 days", "download", 7),
             row("First-time downloads, last 30 days", "download", 30),
             row("Redownloads, last 30 days", "redownload", 30),
             row("Updates, last 30 days", "update", 30, compare=False)]
    if any(kinds["iap"].values()):
        lines.append(row("In-app purchases, last 30 days", "iap", 30))
    lines += [f"| First-time downloads since {first_fetched} (first day fetched) | "
              f"{sum(v for k, v in kinds['download'].items() if k >= first_fetched)} | | |", ""]
    if not A.covered(d.sales_days, last - dt.timedelta(days=30), 30):
        notes.append("Less than 60 days of Sales reports on disk: the 30-day comparison is not available yet "
                     "(raise `sales_days`, up to 365, and fetch again).")
    lines.append("Last 14 days: " + ", ".join(
        f"{short(x)} {kinds['download'].get(x.isoformat(), 0)}" for x in A.days_between(last - dt.timedelta(days=13), last)))
    lines.append("")
    first30 = last - dt.timedelta(days=29)
    countries = A.sales_breakdown(d.sales_rows, "Country Code", first30, last)
    device_split = A.sales_breakdown(d.sales_rows, "Device", first30, last)
    if countries:
        lines += ["Countries, 30 days: " + ", ".join(f"{c} {n}" for c, n in countries.most_common(10)), "",
                  "Devices, 30 days: " + ", ".join(f"{c} {n}" for c, n in device_split.most_common()), ""]
    if kinds["download"]:
        best = max(kinds["download"].items(), key=lambda kv: kv[1])
        lines += [f"Best day in the data: {best[1]} on {best[0]}.", ""]
    # cross-check with Analytics over the same calendar days (up to 28; the two reports use different clocks)
    analytics_total = A.total_series(d.by_source)
    if analytics_total:
        end = min(last, A.day(max(analytics_total)))
        start = max(end - dt.timedelta(days=27), A.day(min(analytics_total)))
        length = (end - start).days + 1
        if length >= 7 and A.covered(d.sales_days, end, length):
            s = A.window(kinds["download"], end, length)
            a = A.window(analytics_total, end, length)
            lines += [f"Cross-check, {start} to {end}: Sales {s} (Pacific days) vs Analytics {a} (UTC days), "
                      f"{fmt_change(a, s)}. A few percent is normal: the two reports cut days at different hours.", ""]
    return lines


def section_downloads_from_analytics(d: AppData) -> List[str]:
    total = A.total_series(d.by_source)
    if not total:
        return ["## Downloads", "", "No download data on disk yet.", ""]
    last = A.day(max(total))
    lines = ["## Downloads (Analytics Reports, UTC days)", "", f"Data up to **{last}** (UTC). First-time downloads only.", "",
             "| | Period | Previous period | Change |", "|---|---:|---:|---:|"]
    for length in (7, 30):
        now, prev = A.window(total, last, length), A.window(total, last - dt.timedelta(days=length), length)
        enough = (last - dt.timedelta(days=2 * length - 1)).isoformat() >= min(total)
        lines.append(f"| Last {length} days | {now} | {prev if enough else '—'} | {fmt_change(now, prev) if enough else '—'} |")
    lines += ["", "Last 14 days: " + ", ".join(
        f"{short(x)} {total.get(x.isoformat(), 0)}" for x in A.days_between(last - dt.timedelta(days=13), last)), ""]
    return lines


def section_sources(d: AppData, usage, notes: List[str]) -> List[str]:
    if not d.by_source:
        return ["## Where users come from", "",
                "No Analytics download report on disk yet (needs an ONGOING Analytics Report request; Apple delivers "
                "the first files 1-2 days after it is created).", ""]
    dl_last = A.day(max(d.by_source))
    u_start = u_last = None
    if usage:
        _, u_start, u_last, _ = usage
    table = A.source_table(d.by_source, d.sessions, d.installs, dl_last, u_start, u_last, d.cfg.min_sample)
    m = d.cfg.min_sample
    lines = ["## Where users come from (Analytics Reports, UTC days)", "",
             f"Downloads: all users, up to **{dl_last}**."
             + (f" Usage columns: first-time installs downloaded {u_start} to {u_last}, devices that share analytics "
                "with developers only." if usage else " No usage report yet, so only downloads are shown."), "",
             "| Source | 7 days | Previous 7 | 30 days | Next-day return | Deleted within 7 days | Median minutes on download day |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    dl_first = A.day(min(d.by_source))
    has_prev = dl_first <= dl_last - dt.timedelta(days=13)
    full30 = dl_first <= dl_last - dt.timedelta(days=29)
    for r in table["rows"]:
        name = r["source"]
        label = f"**{name}**" if name == "All sources" else f"{name} ({SOURCE_HINT.get(name, 'other')})"
        lines.append(f"| {label} | {r['d7']} | {r['p7'] if has_prev else '—'} | {r['d30']}{'' if full30 else '*'} | "
                     f"{fmt_rate(r.get('return1'), m)} | {fmt_rate(r.get('deleted7'), m)} | {fmt_minutes(r.get('minutes'), m)} |")
    lines += ["", f"\"too few\" = fewer than {m} devices behind the rate: do not read anything into it."]
    if not full30:
        lines.append(f"\\* Analytics download data starts on {dl_first}: fewer than 30 days so far.")
    tests = table["tests"]
    if tests:
        names = {"return1": "Next-day return", "deleted7": "Deleted within 7 days"}
        sig = [t for t in tests if t["significant"]]
        lines += ["", f"Differences between sources (Fisher exact test, each source vs all others, "
                      f"Bonferroni over {len(tests)} test(s), threshold p < {tests[0]['threshold']:.3f}):"]
        for t in tests:
            verdict = "significant" if t["significant"] else "not significant"
            lines.append(f"- {names[t['metric']]}, {t['source']}: {t['rate'] * 100:.0f} % vs {t['other_rate'] * 100:.0f} % "
                         f"(n = {t['n']} vs {t['other_n']}), p = {t['p']:.3f}, {verdict}.")
        if not sig:
            lines.append("- None of these gaps is statistically significant: do not rank sources on them yet.")
    elif usage:
        lines += ["", "Not enough devices per source to test whether sources differ."]
    lines.append("")
    return lines


def section_usage(d: AppData, usage, notes: List[str]) -> List[str]:
    if not usage:
        if d.sessions or d.installs:
            notes.append("Usage reports are on disk but do not cover enough non-provisional days yet.")
        return ["## Retention and usage", "", "No usage report on disk yet (App Sessions and App Store Installation "
                "and Deletion reports come with the ONGOING Analytics Report request).", ""]
    first, start, last, newest = usage
    daily = A.usage_daily(d.sessions, d.installs)
    p = d.cfg.provisional_days
    ret = A.retention(d.sessions, d.installs, start, last, (1, 7, 14))
    m = d.cfg.min_sample
    lines = ["## Retention (first-time installs, devices that share analytics)", "",
             f"Cohorts downloaded from {start} to {last} (each N only uses cohorts old enough for N):", "",
             "| Day | Active that day | Cohort | Rate |", "|---|---:|---:|---:|"]
    for n, label in ((1, "Next day"), (7, "Day 7"), (14, "Day 14")):
        k, base = ret[n]
        rate = fmt_rate((k, base), m)
        lines.append(f"| {label} | {k} | {base} | {rate.split(' (')[0] if base >= m else rate} |")
    lines += ["", "Retention here = devices with a session exactly on day N after the download, not \"came back at "
              "least once\". Sessions rows do not say whether the download was first-time, so a few redownloaders "
              "can inflate the numerator.", ""]

    def total(key, end, length=7):
        return sum(daily.get((end - dt.timedelta(days=i)).isoformat(), {}).get(key, 0) for i in range(length))

    week = last - dt.timedelta(days=7)
    has_prev = week - dt.timedelta(days=6) >= first
    provisional = [x for x in A.days_between(last + dt.timedelta(days=1), newest)]
    lines += ["## Usage, week over week (Analytics Reports, UTC days)", "",
              f"Week {last - dt.timedelta(days=6)} to **{last}**"
              + (f"; {', '.join(str(x) for x in provisional)} excluded: Apple still revises the last {p} day(s) "
                 "(about 70 % of sessions are in the next-day file, 96 % at D+2, 100 % at D+3)." if provisional else "."), "",
              "| | 7 days | Previous 7 | Change |", "|---|---:|---:|---:|"]
    for label, key in (("Sessions", "sessions"), ("Installs (all kinds)", "installs"), ("Deletions", "deletes")):
        now, prev = total(key, last), total(key, week)
        lines.append(f"| {label} | {now} | {prev if has_prev else '—'} | {fmt_change(now, prev) if has_prev else '—'} |")

    def per_session(end):
        n = total("sessions", end)
        return f"{total('seconds', end) / 60 / n:.1f} min" if n else "—"

    def per_day(end):
        return f"{total('devices', end) / 7:.0f}"

    lines += [f"| Average session length | {per_session(last)} | {per_session(week) if has_prev else '—'} | |",
              f"| Active devices per day (average, approx.) | {per_day(last)} | {per_day(week) if has_prev else '—'} | |", ""]
    s0, t0 = A.first_day_share(d.sessions, start, last)
    minutes = A.first_day_minutes(d.sessions, start, last)
    if s0 is not None and minutes:
        lines += [f"On the download day itself ({start} to {last}): {s0 * 100:.0f} % of sessions and "
                  f"{(t0 or 0) * 100:.0f} % of time; median {fmt_min(A.weighted_median(minutes))} min per device (n = {len(minutes)}).", ""]
    first_dl = A.total_series(d.by_source)
    got, dl, n_days = A.coverage(daily, first_dl, start, last)
    if dl:
        lines += [f"Coverage: {got} first-time installs in usage reports for {dl} first-time downloads over the same "
                  f"{n_days} UTC days, about {got / dl * 100:.0f} %. Usage only counts devices that share analytics "
                  "with developers; the rest is invisible here.", ""]
    else:
        notes.append("Coverage unknown: no Analytics download report for the usage days.")
    lines += ["Sessions, last 14 days (* = provisional): " + ", ".join(
        f"{short(x)} {daily.get(x.isoformat(), {}).get('sessions', 0)}{'*' if x > last else ''}"
        for x in A.days_between(newest - dt.timedelta(days=13), newest)), ""]
    lines += [section_crashes(d), ""]
    return lines


def section_crashes(d: AppData) -> str:
    if not d.crashes:
        return ("Crashes: no crash report file received from Apple. That is not the same as zero crashes "
                "(Apple only sends this report when it has data above its privacy thresholds).")
    columns = [c for c in next(iter(d.crashes.values()))[0].keys() if "crash" in c.lower()]
    if not columns:
        return f"Crashes: {len(d.crashes)} day(s) of crash data on disk; columns not recognised, read the files directly."
    total = sum(A.num(r.get(columns[0])) for rows in d.crashes.values() for r in rows)
    return (f"Crashes: {total} in Apple's crash report ({min(d.crashes)} to {max(d.crashes)}, column \"{columns[0]}\"; "
            "devices that share analytics only).")


def section_ranks(d: AppData) -> List[str]:
    if not d.ranks:
        return []
    when, now = d.ranks[-1]
    before_when, before = (d.ranks[-2] if len(d.ranks) > 1 else (None, None))
    lines = []
    if now.get("keywords"):
        lines += ["## Keyword ranks (public App Store search, top 200)", "",
                  f"Snapshot {when}" + (f", compared with {before_when}." if before else " (first snapshot)."), "",
                  "| Storefront | Keyword | Now | Before | Move |", "|---|---|---:|---:|---:|"]
        for key, pos in now["keywords"].items():
            country, term = key.split(":", 1)
            old = (before or {}).get("keywords", {}).get(key, "n/a") if before else "n/a"
            move = ""
            if isinstance(pos, int) and isinstance(old, int):
                move = f"{old - pos:+d}" if old != pos else "="
            elif isinstance(pos, int) and old is None:
                move = "new"
            elif pos is None and isinstance(old, int):
                move = "lost"
            lines.append(f"| {country.upper()} | {term} | {_pos(pos)} | {_pos(old)} | {move} |")
        lines += ["", "Positions move day to day and differ per device and account: watch trends, not single moves.", ""]
    ratings = now.get("ratings") or {}
    old_ratings = (before or {}).get("ratings") or {}
    lines += ["## Ratings", "", ("Ratings (count, average) per storefront: " + ", ".join(
        f"{c.upper()} {n} ({avg}★" + (f", +{n - old_ratings[c][0]} since {before_when}" if c in old_ratings and n > old_ratings[c][0] else "")
        + ")" for c, (n, avg) in sorted(ratings.items(), key=lambda kv: -kv[1][0])) if ratings
        else "No rating visible in the checked storefronts (Apple shows a count only after a few ratings)."), ""]
    return lines


def _pos(value) -> str:
    if value == "n/a":
        return "n/a"
    if value is None:
        return ">200"
    return str(value)


def section_reviews(d: AppData) -> List[str]:
    if d.reviews is None:
        return []
    pending = [r for r in d.reviews if not r.get("answered")]
    lines = ["## Reviews without a reply", "", f"{len(d.reviews)} written review(s), {len(pending)} without a reply.", ""]
    for r in pending[:20]:
        lines.append(f"- `{r.get('id', '?')}` {r.get('date', '')} {r.get('territory') or ''} {r.get('rating')}★ "
                     f"\"{clip(r.get('title'), 80)}\": {clip(r.get('body'))}")
    if pending:
        lines += ["", "Replies are public. Draft them freely; post one only after the user approves the exact text."]
    lines.append("")
    return lines


def section_version(d: AppData) -> List[str]:
    if not d.versions:
        return []
    v = d.versions[0]
    return ["## Latest version", "", f"{v['version']} ({v['state']}), created {v['created']}.", ""]


def build(cfg, app, today: Optional[str] = None) -> str:
    d = AppData(cfg, app)
    today = today or dt.date.today().isoformat()
    notes: List[str] = []
    usage = A.usage_window(d.sessions, d.installs, cfg.provisional_days, cfg.cohort_days)
    lines = [f"# App Store audit: {d.name} ({app.app_id})", "",
             f"Generated {today} from official App Store Connect data stored locally. Sales days are Pacific time, "
             "Analytics days are UTC, and both stop at yesterday.", ""]
    lines += section_sales(d, notes)
    lines += section_sources(d, usage, notes)
    summary = d.referrers(30)
    if summary and summary["named"]:
        lines += R.render(summary)
    lines += section_usage(d, usage, notes)
    lines += section_ranks(d)
    lines += section_reviews(d)
    lines += section_version(d)
    if notes:
        lines += ["## Data notes", ""] + [f"- {n}" for n in notes] + [""]
    return "\n".join(lines)


def write(cfg, app, today: Optional[str] = None) -> Tuple[str, str]:
    text = build(cfg, app, today)
    folder = os.path.join(cfg.app_dir(app.app_id), "reports")
    ensure_dir(folder)
    path = os.path.join(folder, (today or dt.date.today().isoformat()) + ".md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path, text


# ---------------------------------------------------------------- chart data (JSON for an inline chart)

def chart_downloads(cfg, app, days: int = 60) -> dict:
    d = AppData(cfg, app)
    if d.by_source:
        last = A.day(max(d.by_source))
        span = A.days_between(last - dt.timedelta(days=days - 1), last)
        totals = Counter()
        for x in span:
            totals.update(d.by_source.get(x.isoformat(), Counter()))
        series = [s for s, _ in totals.most_common()]
        rows = [dict({"date": x.isoformat()}, **{s: d.by_source.get(x.isoformat(), Counter()).get(s, 0) for s in series})
                for x in span]
        return {"title": "First-time downloads per day, by source", "days": "UTC", "origin": "Analytics Reports",
                "series": series, "stacked": True, "rows": rows}
    kinds = A.sales_by_kind(d.sales_rows)
    if d.sales_days:
        last = A.day(d.sales_days[-1])
        span = A.days_between(last - dt.timedelta(days=days - 1), last)
        return {"title": "First-time downloads per day", "days": "Pacific", "origin": "Sales reports",
                "series": ["downloads"], "stacked": False,
                "rows": [{"date": x.isoformat(), "downloads": kinds["download"].get(x.isoformat(), 0)} for x in span]}
    return {"title": "First-time downloads per day", "series": [], "rows": []}


def chart_usage(cfg, app, days: int = 30) -> dict:
    d = AppData(cfg, app)
    daily = A.usage_daily(d.sessions, d.installs)
    if not daily or not d.sessions:
        return {"title": "Daily usage", "series": [], "rows": []}
    newest = A.day(max(d.sessions))
    solid = newest - dt.timedelta(days=cfg.provisional_days)
    rows = [{"date": k, "sessions": v["sessions"], "active_devices": v["devices"], "deletions": v["deletes"],
             "provisional": A.day(k) > solid} for k, v in sorted(daily.items())[-days:]]
    return {"title": "Daily usage (devices that share analytics)", "days": "UTC", "origin": "Analytics Reports",
            "series": ["sessions", "active_devices", "deletions"], "stacked": False,
            "note": "Rows with provisional=true are still being revised by Apple: draw them dashed or faded.",
            "rows": rows}


def to_json(value) -> str:
    return json.dumps(value, ensure_ascii=False)
