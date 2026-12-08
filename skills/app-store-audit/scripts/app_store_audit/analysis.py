"""Pure analysis of App Store Connect reports (no network). Every function here is unit-tested.

Two clocks, never mixed silently:
- Sales reports (SALES / SUMMARY / DAILY) are Pacific-time days.
- Analytics Reports are UTC days.
Both stop at "yesterday" in their own time zone.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import math
import os
import statistics
from collections import Counter, defaultdict
from typing import Dict, Iterable, List, Optional, Tuple

# ---------------------------------------------------------------- small helpers

def num(value) -> int:
    """Number in a report cell. Apple sometimes leaves a cell empty (small groups): empty -> 0."""
    if value is None:
        return 0
    text = str(value).strip()
    if not text:
        return 0
    try:
        return int(float(text))
    except ValueError:
        return 0


def devices(row: dict) -> int:
    """Devices in an App Sessions row. An empty "Unique Devices" cell with >= 1 session still means >= 1 device."""
    return num(row.get("Unique Devices")) or (1 if num(row.get("Sessions")) else 0)


def day(value) -> dt.date:
    return value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value)[:10])


def days_between(start: dt.date, end: dt.date) -> List[dt.date]:
    return [start + dt.timedelta(days=i) for i in range((end - start).days + 1)] if end >= start else []


def window(series: Dict[str, int], end: dt.date, length: int) -> int:
    """Sum of a {YYYY-MM-DD: value} series over `length` days ending on `end` (inclusive)."""
    return sum(series.get((end - dt.timedelta(days=i)).isoformat(), 0) for i in range(length))


def pct_change(now: int, before: int) -> Optional[float]:
    return None if not before else (now - before) / before * 100


def parse_tsv(text: str) -> List[dict]:
    text = text.lstrip("﻿")
    return list(csv.DictReader(io.StringIO(text), delimiter="\t"))


def read_tsv(path: str) -> List[dict]:
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


# ---------------------------------------------------------------- time zones

def _pacific():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("America/Los_Angeles")
    except Exception:  # no tz database (rare): fall back to standard time
        return dt.timezone(dt.timedelta(hours=-8))


def pacific_yesterday(now_utc: Optional[dt.datetime] = None) -> dt.date:
    """Last complete Sales day: yesterday in Pacific time (UTC-8, or UTC-7 in summer)."""
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    return now_utc.astimezone(_pacific()).date() - dt.timedelta(days=1)


def utc_yesterday(now_utc: Optional[dt.datetime] = None) -> dt.date:
    """Last complete Analytics day: yesterday in UTC."""
    now_utc = now_utc or dt.datetime.now(dt.timezone.utc)
    return now_utc.astimezone(dt.timezone.utc).date() - dt.timedelta(days=1)


# ---------------------------------------------------------------- Sales reports (Pacific days, whole account)

FIRST_DOWNLOAD = {"1", "1F", "1T", "1E", "1EP", "1EU", "F1"}


def product_kind(product_type: str) -> str:
    """Product Type Identifier -> download / redownload / update / iap / other."""
    pti = (product_type or "").strip().upper()
    if pti in FIRST_DOWNLOAD:
        return "download"
    if pti.startswith("3") or pti == "F3":
        return "redownload"
    if pti.startswith("7") or pti == "F7":
        return "update"
    if pti.startswith("IA") or pti.startswith("FI"):
        return "iap"
    return "other"


def load_sales(folder: str) -> Tuple[List[dict], List[str]]:
    """All rows of every saved daily file, and the list of days fetched (a day with no sale at all is a .none file)."""
    rows, fetched = [], []
    if not os.path.isdir(folder):
        return rows, fetched
    for name in sorted(os.listdir(folder)):
        stem, ext = os.path.splitext(name)
        if ext not in (".tsv", ".none") or len(stem) != 10:
            continue
        fetched.append(stem)
        if ext == ".tsv":
            rows += read_tsv(os.path.join(folder, name))
    return rows, sorted(set(fetched))


def app_sales_rows(rows: Iterable[dict], app_id: str) -> List[dict]:
    """Sales reports cover ALL apps of the account: keep the app (by Apple Identifier) and its in-app
    purchases (Parent Identifier = the app's SKU)."""
    rows = list(rows)
    skus = {r.get("SKU") for r in rows if r.get("Apple Identifier") == str(app_id) and r.get("SKU")}
    return [r for r in rows if r.get("Apple Identifier") == str(app_id)
            or (skus and r.get("Parent Identifier") in skus)]


def sales_date(row: dict) -> str:
    return dt.datetime.strptime(row["Begin Date"].strip(), "%m/%d/%Y").date().isoformat()


def sales_by_kind(app_rows: Iterable[dict]) -> Dict[str, Counter]:
    out: Dict[str, Counter] = defaultdict(Counter)
    for row in app_rows:
        out[product_kind(row.get("Product Type Identifier"))][sales_date(row)] += num(row.get("Units"))
    return out


def sales_breakdown(app_rows: Iterable[dict], column: str, first: dt.date, last: dt.date) -> Counter:
    """First-time downloads per country / device between two Pacific days."""
    out = Counter()
    for row in app_rows:
        if product_kind(row.get("Product Type Identifier")) == "download" and first <= day(sales_date(row)) <= last:
            out[row.get(column) or "?"] += num(row.get("Units"))
    return out


def covered(fetched: Iterable[str], end: dt.date, length: int) -> bool:
    have = set(fetched)
    return all((end - dt.timedelta(days=i)).isoformat() in have for i in range(length))


# ---------------------------------------------------------------- Analytics Reports (UTC days)

def latest_by_date(folder: str, app_id: Optional[str] = None) -> Tuple[Dict[str, List[dict]], Counter]:
    """{YYYY-MM-DD: rows} for one Analytics report.

    Each daily file holds several dates and each date comes back in later files, more complete
    (sessions: ~70 % the next day, ~96 % at D+2, 100 % at D+3). Never add files up: for every date,
    keep the rows of the most recent file (files are named by processing date) that contains it.
    Also returns how many files contained each date."""
    by_day: Dict[str, List[dict]] = {}
    revisions: Counter = Counter()
    if not os.path.isdir(folder):
        return by_day, revisions
    for name in sorted(os.listdir(folder)):
        if not name.endswith((".tsv", ".csv")):
            continue
        rows: Dict[str, List[dict]] = defaultdict(list)
        for row in read_tsv(os.path.join(folder, name)):
            if app_id and row.get("App Apple Identifier") not in (None, "", str(app_id)):
                continue
            if row.get("Date"):
                rows[row["Date"][:10]].append(row)
        for date in rows:
            revisions[date] += 1
        by_day.update(rows)
    return by_day, revisions


def downloads_by_source(by_day: Dict[str, List[dict]]) -> Dict[str, Counter]:
    """{date: Counter(source -> first-time downloads)} from "App Downloads Standard"."""
    out: Dict[str, Counter] = {}
    for date, rows in by_day.items():
        counts = Counter()
        for row in rows:
            if row.get("Download Type") == "First-time download":
                counts[row.get("Source Type") or "Unavailable"] += num(row.get("Counts"))
        out[date] = counts
    return out


def total_series(by_source: Dict[str, Counter], source: Optional[str] = None) -> Dict[str, int]:
    return {d: (c.get(source, 0) if source else sum(c.values())) for d, c in by_source.items()}


def _is_first_install(row: dict) -> bool:
    return row.get("Event") == "Install" and row.get("Download Type") == "First-time download"


def _install_devices(row: dict) -> int:
    return num(row.get("Unique Devices")) or num(row.get("Counts"))


def usage_daily(sessions: Dict[str, List[dict]], installs: Dict[str, List[dict]]) -> Dict[str, dict]:
    """Per UTC day: sessions, seconds, active devices (sum over rows, approximate), installs, first-time installs, deletions."""
    out = {}
    for date in sorted(set(sessions) | set(installs)):
        s, i = sessions.get(date, []), installs.get(date, [])
        out[date] = {
            "sessions": sum(num(r.get("Sessions")) for r in s),
            "seconds": sum(num(r.get("Total Session Duration")) for r in s),
            "devices": sum(devices(r) for r in s),
            "installs": sum(num(r.get("Counts")) for r in i if r.get("Event") == "Install"),
            "first_installs": sum(num(r.get("Counts")) for r in i if _is_first_install(r)),
            "deletes": sum(num(r.get("Counts")) for r in i if r.get("Event") == "Delete"),
        }
    return out


def _source_ok(row: dict, source: Optional[str]) -> bool:
    return source is None or (row.get("Source Type") or "Unavailable") == source


def cohorts(installs: Dict[str, List[dict]], source: Optional[str] = None) -> Counter:
    """First-time-install cohorts: devices per App Download Date (only devices that share analytics)."""
    out = Counter()
    for rows in installs.values():
        for row in rows:
            if _is_first_install(row) and row.get("App Download Date") and _source_ok(row, source):
                out[day(row["App Download Date"])] += _install_devices(row)
    return out


def active_by_age(sessions: Dict[str, List[dict]], last: dt.date, source: Optional[str] = None) -> Dict[dt.date, Counter]:
    """active[download date][age in days] = devices with a session exactly that day (only days <= last)."""
    out: Dict[dt.date, Counter] = defaultdict(Counter)
    for date, rows in sessions.items():
        d = day(date)
        if d > last:
            continue
        for row in rows:
            if row.get("App Download Date") and _source_ok(row, source):
                got = day(row["App Download Date"])
                out[got][(d - got).days] += devices(row)
    return out


def retention(sessions, installs, start: dt.date, last: dt.date, ages=(1, 7, 14),
              source: Optional[str] = None) -> Dict[int, Tuple[int, int]]:
    """Day-N retention = devices active EXACTLY on day N after their first-time download, over the
    cohorts that are complete for N (download date between start and last - N). Not "came back at
    least once". Returns {N: (active devices, cohort devices)}."""
    base, active = cohorts(installs, source), active_by_age(sessions, last, source)
    out = {}
    for n in ages:
        days = days_between(start, last - dt.timedelta(days=n))
        out[n] = (sum(active[c][n] for c in days), sum(base[c] for c in days))
    return out


def deleted_within(installs, start: dt.date, last: dt.date, within: int = 7,
                   source: Optional[str] = None) -> Tuple[int, int]:
    """Deletions on the download day or the next within-1 days, over first-time-install cohorts complete
    for that delay. Returns (deleted, cohort devices)."""
    end = last - dt.timedelta(days=within - 1)
    base = cohorts(installs, source)
    wanted = set(days_between(start, end))
    deleted = 0
    for date, rows in installs.items():
        d = day(date)
        if d > last:
            continue
        for row in rows:
            if row.get("Event") == "Delete" and row.get("App Download Date") and _source_ok(row, source):
                got = day(row["App Download Date"])
                if got in wanted and 0 <= (d - got).days <= within - 1:
                    deleted += _install_devices(row)
    return deleted, sum(base[c] for c in wanted)


def first_day_minutes(sessions, start: dt.date, last: dt.date, source: Optional[str] = None) -> List[float]:
    """Minutes per device on the download day (one value per device, device-weighted)."""
    out: List[float] = []
    for date, rows in sessions.items():
        d = day(date)
        if not start <= d <= last:
            continue
        for row in rows:
            if (row.get("App Download Date") or "")[:10] == date[:10] and _source_ok(row, source):
                n = devices(row)
                if n:
                    out += [num(row.get("Total Session Duration")) / 60 / n] * n
    return out


def first_day_share(sessions, start: dt.date, last: dt.date) -> Tuple[Optional[float], Optional[float]]:
    """Share of sessions and of time that happen on the download day itself."""
    s0 = t0 = s_all = t_all = 0
    for date, rows in sessions.items():
        d = day(date)
        if not start <= d <= last:
            continue
        for row in rows:
            s, t = num(row.get("Sessions")), num(row.get("Total Session Duration"))
            s_all, t_all = s_all + s, t_all + t
            if (row.get("App Download Date") or "")[:10] == date[:10]:
                s0, t0 = s0 + s, t0 + t
    return (s0 / s_all if s_all else None), (t0 / t_all if t_all else None)


def coverage(daily_usage: Dict[str, dict], first_downloads: Dict[str, int], start: dt.date, last: dt.date):
    """Share of first-time downloads that show up in usage reports (devices sharing analytics).
    Same UTC days on both sides; days missing from the downloads report are skipped."""
    days = [d.isoformat() for d in days_between(start, last) if d.isoformat() in first_downloads]
    installs = sum(daily_usage.get(d, {}).get("first_installs", 0) for d in days)
    downloads = sum(first_downloads[d] for d in days)
    return installs, downloads, len(days)


# ---------------------------------------------------------------- statistics

def _lchoose(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def fisher_exact(a: int, b: int, c: int, d: int) -> float:
    """Two-sided Fisher exact test p-value for the 2x2 table [[a, b], [c, d]] (same convention as SciPy:
    sum of the probabilities of every table at least as unlikely as the observed one)."""
    if min(a, b, c, d) < 0:
        raise ValueError("counts must be >= 0")
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2
    if n == 0 or r1 == 0 or r2 == 0 or c1 == 0 or c1 == n:
        return 1.0
    lo, hi = max(0, c1 - r2), min(r1, c1)

    def logp(x):
        return _lchoose(r1, x) + _lchoose(r2, c1 - x) - _lchoose(n, c1)

    observed = logp(a)
    p = sum(math.exp(logp(x)) for x in range(lo, hi + 1) if logp(x) <= observed + 1e-7)
    return min(1.0, p)


def weighted_median(values: List[float]) -> Optional[float]:
    return statistics.median(values) if values else None


# ---------------------------------------------------------------- composite views used by the report

def source_table(by_source: Dict[str, Counter], sessions, installs, dl_last: dt.date,
                 u_start: Optional[dt.date], u_last: Optional[dt.date], min_sample: int) -> dict:
    """One row per traffic source: downloads 7 d / previous 7 d / 30 d (all users) and, for devices
    sharing analytics, next-day return, deletions within 7 days, median minutes on the download day."""
    totals30 = Counter()
    for i in range(30):
        totals30.update(by_source.get((dl_last - dt.timedelta(days=i)).isoformat(), Counter()))
    sources = [s for s, _ in totals30.most_common() if totals30[s]]
    if u_start and u_last:   # a source seen only in usage reports still gets a row
        for s, n in sorted(Counter({src: sum(v for c, v in cohorts(installs, src).items() if u_start <= c <= u_last)
                                    for src in {(r.get("Source Type") or "Unavailable")
                                                for rows in installs.values() for r in rows}}).items()):
            if n and s not in sources:
                sources.append(s)
    rows = []
    for source in sources + [None]:
        series = total_series(by_source, source)
        row = {"source": source or "All sources",
               "d7": window(series, dl_last, 7),
               "p7": window(series, dl_last - dt.timedelta(days=7), 7),
               "d30": window(series, dl_last, 30)}
        if u_start and u_last:
            row["return1"] = retention(sessions, installs, u_start, u_last, (1,), source)[1]
            row["deleted7"] = deleted_within(installs, u_start, u_last, 7, source)
            minutes = first_day_minutes(sessions, u_start, u_last, source)
            row["minutes"] = (weighted_median(minutes), len(minutes))
        rows.append(row)
    return {"rows": rows, "tests": compare_sources(rows, min_sample)}


def compare_sources(rows: List[dict], min_sample: int, alpha: float = 0.05) -> List[dict]:
    """Each source with enough devices vs all other sources, Fisher exact test, Bonferroni-corrected."""
    tests = []
    per_source = [r for r in rows if r["source"] != "All sources"]
    for metric in ("return1", "deleted7"):
        if not per_source or metric not in per_source[0]:
            continue
        total_k = sum(r[metric][0] for r in per_source)
        total_n = sum(r[metric][1] for r in per_source)
        for r in per_source:
            k, n = r[metric]
            ok, on = total_k - k, total_n - n
            if n < min_sample or on < min_sample:
                continue
            k, ok = min(k, n), min(ok, on)   # guard against inconsistent cells
            tests.append({"metric": metric, "source": r["source"], "rate": k / n, "other_rate": ok / on,
                          "n": n, "other_n": on, "p": fisher_exact(k, n - k, ok, on - ok)})
    for t in tests:
        t["threshold"] = alpha / len(tests)
        t["significant"] = t["p"] < t["threshold"]
    return tests


def usage_window(sessions, installs, provisional_days: int, cohort_days: int):
    """(first, start, last, newest): last = newest day minus the provisional days; start = cohort window start."""
    if not sessions or not installs:
        return None
    newest = day(max(sessions))
    last = newest - dt.timedelta(days=provisional_days)
    first = max(day(min(sessions)), day(min(installs)))
    if last < first:
        return None
    start = max(first, last - dt.timedelta(days=cohort_days - 1))
    return first, start, last, newest
