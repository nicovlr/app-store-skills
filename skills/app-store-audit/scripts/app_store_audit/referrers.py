"""Who sends you users: the referring apps and websites that Apple names in its Detailed reports.

"App Downloads Detailed" and "App Store Discovery and Engagement Detailed" carry a "Source Info" column:
the bundle id of the referring app (App referrer) or the domain of the referring website (Web referrer).
Apple drops every row under 5, so for a small app only the biggest referrers show up. Everything here
is therefore a lower bound, and the share of App referrer downloads that could be named is printed next
to it. The Standard report (complete, no names) gives the totals.
"""
from __future__ import annotations

import datetime as dt
import os
import re
from collections import Counter, defaultdict
from typing import Callable, Dict, List, Optional

from . import analysis as A

# Bundle ids checked against the public lookup API (itunes.apple.com/lookup?bundleId=...) on 2026-12-09.
AI_APPS = {
    "com.openai.chat": "ChatGPT",
    "com.anthropic.claude": "Claude",
    "com.google.Gemini": "Gemini",
    "ai.perplexity.app": "Perplexity",
    "com.microsoft.officemobile": "Microsoft Copilot",
    "ai.x.GrokApp": "Grok",
    "com.deepseek.chat": "DeepSeek",
    "ai.mistral.chat": "Le Chat (Mistral)",
    "com.facebook.stellaapp": "Meta AI",
    "com.quora.app.Experts": "Poe",
    "com.moonshot.kimichat": "Kimi",
    "tech.butterfly.app": "Manus",
    "ai.character.app": "Character AI",
    "com.harrisonstreetlabs.ios.pi": "Pi",
}

# Websites of AI assistants (matched on the domain and its subdomains).
AI_SITES = {
    "chatgpt.com": "ChatGPT", "chat.openai.com": "ChatGPT", "openai.com": "ChatGPT",
    "claude.ai": "Claude", "gemini.google.com": "Gemini", "bard.google.com": "Gemini",
    "perplexity.ai": "Perplexity", "copilot.microsoft.com": "Microsoft Copilot",
    "grok.com": "Grok", "x.ai": "Grok", "chat.deepseek.com": "DeepSeek", "chat.mistral.ai": "Le Chat (Mistral)",
    "meta.ai": "Meta AI", "poe.com": "Poe", "kimi.com": "Kimi", "kimi.moonshot.cn": "Kimi",
    "you.com": "You.com", "phind.com": "Phind", "manus.im": "Manus", "character.ai": "Character AI",
}

FIRST = "First-time download"


def domain_of(info: str) -> str:
    text = (info or "").strip().lower()
    text = re.sub(r"^[a-z]+://", "", text).split("/")[0].split(":")[0]
    return text[4:] if text.startswith("www.") else text


def assistant(source_type: str, info: str) -> Optional[str]:
    """Name of the AI assistant behind a Source Info value, or None."""
    info = (info or "").strip()
    if not info:
        return None
    if source_type == "App referrer":
        return AI_APPS.get(info) or next((n for b, n in AI_APPS.items() if b.lower() == info.lower()), None)
    host = domain_of(info)
    for site, name in AI_SITES.items():
        if host == site or host.endswith("." + site):
            return name
    return None


def named_counts(by_day: Dict[str, List[dict]], start: dt.date, end: dt.date,
                 keep: Callable[[dict], bool]) -> Counter:
    """Counter((source type, source info) -> Counts) over rows with a Source Info, between two UTC days."""
    out = Counter()
    for date, rows in by_day.items():
        if not start <= A.day(date) <= end:
            continue
        for row in rows:
            info = (row.get("Source Info") or "").strip()
            if info and keep(row):
                out[(row.get("Source Type") or "Unavailable", info)] += A.num(row.get("Counts"))
    return out


def summarize(standard: Dict[str, Counter], downloads_detailed: Dict[str, List[dict]],
              discovery_detailed: Dict[str, List[dict]], end: dt.date, days: int = 30,
              names: Optional[Dict[str, str]] = None) -> dict:
    """Totals per source type (Standard, complete) and named referrers (Detailed, rows >= 5 only)."""
    names = names or {}
    start = end - dt.timedelta(days=days - 1)
    first_day = A.day(min(standard)) if standard else end
    start = max(start, first_day)
    by_type = Counter()
    for date, counts in standard.items():
        if start <= A.day(date) <= end:
            by_type.update(counts)
    total = sum(by_type.values())
    downloads = named_counts(downloads_detailed, start, end, lambda r: r.get("Download Type") == FIRST)
    views = named_counts(discovery_detailed, start, end, lambda r: r.get("Event") == "Page view")
    rows = []
    for key in sorted(set(downloads) | set(views), key=lambda k: (-downloads.get(k, 0), -views.get(k, 0), k)):
        source_type, info = key
        ai = assistant(source_type, info)
        rows.append({"source_type": source_type, "source_info": info,
                     "name": ai or names.get(info) or (domain_of(info) if source_type != "App referrer" else info),
                     "ai": bool(ai), "first_downloads": downloads.get(key, 0), "page_views": views.get(key, 0)})
    named_by_type = Counter()
    for r in rows:
        named_by_type[r["source_type"]] += r["first_downloads"]
    ai_downloads = sum(r["first_downloads"] for r in rows if r["ai"])
    referrer_rows = [r for r in rows if r["source_type"] == "App referrer"]
    named_referrer_downloads = sum(r["first_downloads"] for r in referrer_rows)
    top = max(referrer_rows, key=lambda r: (r["first_downloads"], r["page_views"]), default=None)
    return {
        "start": start.isoformat(), "end": end.isoformat(), "days": (end - start).days + 1,
        "first_downloads": total,
        "by_type": dict(by_type.most_common()),
        "share_by_type": {k: v / total for k, v in by_type.most_common()} if total else {},
        "named": rows,
        # capped: the two reports are processed separately and can disagree by a few units
        "named_share_of_type": {k: min(1.0, named_by_type[k] / by_type[k]) if by_type.get(k) else None
                                for k in named_by_type},
        "ai_first_downloads_min": ai_downloads,
        "ai_share_min": ai_downloads / total if total else None,
        "top_referrer": top and top["name"],
        "top_referrer_is_ai": bool(top and top["ai"]),
        "top_referrer_share_of_named": (top["first_downloads"] / named_referrer_downloads
                                        if top and named_referrer_downloads else None),
        "all_named_referrers_ai": bool(referrer_rows) and all(r["ai"] for r in referrer_rows),
    }


def unresolved_bundles(summary: dict, known: Dict[str, str]) -> List[str]:
    return sorted({r["source_info"] for r in summary["named"]
                   if r["source_type"] == "App referrer" and not r["ai"] and r["source_info"] not in known})


def resolve_names(bundle_ids: List[str], cache: Dict[str, str], get, countries=("us", "gb", "fr", "de", "jp")) -> Dict[str, str]:
    """Bundle id -> App Store name with the public lookup API, cached. Unknown ids stay unresolved."""
    for bundle in bundle_ids:
        if bundle in cache:
            continue
        for country in countries:
            try:
                results = get("lookup", {"bundleId": bundle, "country": country}).get("results") or []
            except Exception:
                results = []
            if results:
                cache[bundle] = results[0].get("trackName") or bundle
                break
    return cache


def pct(value: Optional[float]) -> str:
    return "—" if value is None else f"{value * 100:.0f} %"


def render(summary: dict, absolute: bool = True) -> List[str]:
    s = summary
    lines = ["## Who sends you users (referring apps and websites, Analytics Reports, UTC days)", "",
             f"{s['start']} to **{s['end']}** ({s['days']} days)."]
    if not s["first_downloads"]:
        return lines + ["", "No Analytics download report on disk for these days.", ""]
    if absolute:
        lines += ["", "| Source type | First-time downloads | Share |", "|---|---:|---:|"]
        lines += [f"| {k} | {v} | {pct(s['share_by_type'][k])} |" for k, v in s["by_type"].items()]
    else:
        lines += ["", "| Source type | Share of first-time downloads |", "|---|---:|"]
        lines += [f"| {k} | {pct(s['share_by_type'][k])} |" for k in s["by_type"]]
    lines.append("")
    if not s["named"]:
        lines += ["No referring app or website is named in the Detailed reports for these days. Apple drops every "
                  "Detailed row under 5, so small referrers stay anonymous. App Store Connect on the web "
                  "(Analytics > Acquisition) may still show their names.", ""]
        return lines
    lines.append("Named by Apple (Detailed reports; only rows of 5 or more survive, so these are minimums):")
    if absolute:
        lines += ["", "| Referrer | Type | AI assistant | First-time downloads | Product page views |",
                  "|---|---|---|---:|---:|"]
    else:
        lines += ["", "| Referrer | Type | AI assistant | Share of named first-time downloads |", "|---|---|---|---:|"]
    named_total = sum(r["first_downloads"] for r in s["named"])
    for r in s["named"]:
        label = r["name"] if r["name"] == r["source_info"] else f"{r['name']} (`{r['source_info']}`)"
        head = f"| {label} | {r['source_type']} | {'yes' if r['ai'] else 'no'} |"
        if absolute:
            lines.append(f"{head} {r['first_downloads']} | {r['page_views']} |")
        else:
            share = pct(r["first_downloads"] / named_total) if named_total else "—"
            lines.append(f"{head} {share} |")
    lines.append("")
    for source, share in s["named_share_of_type"].items():
        if share is not None:
            lines.append(f"- {source}: {pct(share)} of its first-time downloads carry a name; the rest sit in rows under 5.")
    if s["top_referrer"]:
        lines.append(f"- Top referring app: **{s['top_referrer']}**"
                     + (" (an AI assistant)" if s["top_referrer_is_ai"] else "")
                     + (f", {pct(s['top_referrer_share_of_named'])} of the named App referrer downloads." if s["top_referrer_share_of_named"] is not None else "."))
    if s["ai_share_min"]:
        lines.append(f"- AI assistants: at least {pct(s['ai_share_min'])} of all first-time downloads (named rows only).")
    lines.append("")
    return lines
