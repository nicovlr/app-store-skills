"""Keywords: where you rank for a term, who you are up against, and what your keyword field wastes.

- `check`: public iTunes Search API (top 200 per storefront, no account). For each term: your position,
  how many apps answer it (capped at 200 by Apple), the top results with their rating counts, and how many
  of the top 10 carry every word of the term in their name.
- `lint`: your own metadata per locale (App Store Connect API, read-only): name, subtitle and keyword
  field, checked against Apple's search guidance (developer.apple.com/app-store/search/): 100 characters,
  commas without spaces, no word already in the name or subtitle, plurals count as duplicates, no "app".
"""
from __future__ import annotations

import re
import statistics
import unicodedata
from typing import Callable, Dict, List, Optional

KEYWORD_LIMIT, NAME_LIMIT, SUBTITLE_LIMIT = 100, 30, 30
GENERIC = {"app", "apps", "game", "games", "iphone", "ipad", "ios", "free", "best"}


# ---------------------------------------------------------------- words

def fold(text: str) -> str:
    """Lower case without accents: 'Löschen' -> 'loschen'."""
    text = unicodedata.normalize("NFKD", text or "").lower()
    return "".join(c for c in text if not unicodedata.combining(c))


def words(text: str) -> List[str]:
    return [w for w in re.split(r"[^\w]+", fold(text)) if w]


def stem(word: str) -> str:
    """Very small plural folding (Apple counts plurals as duplicates): photos -> photo, boxes -> box,
    stories -> story. Language-agnostic enough for -s / -es / -ies; leaves short words alone."""
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("ses", "xes", "zes", "ches", "shes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


# ---------------------------------------------------------------- lint

def lint_locale(locale: str, name: str, subtitle: str, keywords: str) -> dict:
    """Findings for one locale. Every finding is something Apple's own guidance says to avoid."""
    findings: List[str] = []
    raw = keywords or ""
    used = len(raw)
    terms = [t for t in raw.split(",")]
    if used > KEYWORD_LIMIT:
        findings.append(f"keyword field is {used} characters, over Apple's limit of {KEYWORD_LIMIT}")
    spaces = sum(1 for t in terms if t != t.strip())
    if spaces:
        findings.append(f"{spaces} space(s) around commas: wasted characters (Apple: commas, no spaces)")
    empty = sum(1 for t in terms if not t.strip()) if raw.strip() else 0
    if empty:
        findings.append(f"{empty} empty entr{'y' if empty == 1 else 'ies'} (double or trailing comma)")
    indexed = {stem(w): w for w in words(name) + words(subtitle)}
    seen: Dict[str, str] = {}
    repeated, duplicated, generic = [], [], []
    for w in words(raw):
        s = stem(w)
        if s in indexed:
            repeated.append(w)
        elif s in seen:
            duplicated.append(w)
        if w in GENERIC:
            generic.append(w)
        seen.setdefault(s, w)
    if repeated:
        findings.append("already in the name or subtitle (Apple already indexes them): " + ", ".join(sorted(set(repeated))))
    if duplicated:
        findings.append("repeated inside the field (plurals count as duplicates): " + ", ".join(sorted(set(duplicated))))
    if generic:
        findings.append("generic words Apple says to avoid or that add nothing: " + ", ".join(sorted(set(generic))))
    if name and len(name) > NAME_LIMIT:
        findings.append(f"name is {len(name)} characters (limit {NAME_LIMIT})")
    if subtitle and len(subtitle) > SUBTITLE_LIMIT:
        findings.append(f"subtitle is {len(subtitle)} characters (limit {SUBTITLE_LIMIT})")
    wasted = spaces + sum(len(w) + 1 for w in set(repeated) | set(duplicated))
    if not raw.strip():
        findings.append("keyword field is empty")
    return {"locale": locale, "name": name, "subtitle": subtitle, "keywords": raw, "used": used,
            "free": max(0, KEYWORD_LIMIT - used), "wasted_estimate": min(used, wasted), "findings": findings}


def render_lint(results: List[dict]) -> List[str]:
    lines = ["# Keyword field check (per locale)", "",
             "Rules from Apple's search guidance: 100 characters, commas without spaces, do not repeat words of the "
             "name or subtitle, plurals count as duplicates, avoid \"app\" and competitor or trademarked names.", "",
             "| Locale | Name | Subtitle | Keywords used | Free | Wasted (est.) | Findings |", "|---|---|---|---:|---:|---:|---:|"]
    for r in results:
        lines.append(f"| {r['locale']} | {r['name']} | {r['subtitle'] or '—'} | {r['used']}/100 | {r['free']} | "
                     f"{r['wasted_estimate']} | {len(r['findings'])} |")
    lines.append("")
    for r in results:
        if r["findings"]:
            lines += [f"## {r['locale']}", "", f"Keywords: `{r['keywords']}`", ""] + [f"- {f}" for f in r["findings"]] + [""]
    return lines


# ---------------------------------------------------------------- App Store Connect metadata (GET only)

EDITABLE = {"PREPARE_FOR_SUBMISSION", "DEVELOPER_REJECTED", "REJECTED", "METADATA_REJECTED", "WAITING_FOR_REVIEW",
            "IN_REVIEW", "INVALID_BINARY", "PENDING_DEVELOPER_RELEASE"}


def fetch_localizations(client, app_id: str) -> dict:
    """Name and subtitle (appInfoLocalizations) and keywords / whatsNew / promotional text
    (appStoreVersionLocalizations) of the newest version, per locale."""
    infos = list(client.paginate(f"/v1/apps/{app_id}/appInfos?limit=50"))
    info = next((i for i in infos if (i.get("attributes") or {}).get("appStoreState") != "READY_FOR_SALE"
                 and (i.get("attributes") or {}).get("state") not in ("READY_FOR_DISTRIBUTION",)), None) or (infos[0] if infos else None)
    names = {}
    if info:
        for loc in client.paginate(f"/v1/appInfos/{info['id']}/appInfoLocalizations?limit=200"):
            a = loc.get("attributes") or {}
            names[a.get("locale")] = {"name": a.get("name") or "", "subtitle": a.get("subtitle") or ""}
    versions = list(client.paginate(f"/v1/apps/{app_id}/appStoreVersions?limit=10"))
    versions.sort(key=lambda v: (v.get("attributes") or {}).get("createdDate") or "", reverse=True)
    out = {"versions": [], "locales": {}}
    for v in versions[:2]:
        a = v.get("attributes") or {}
        entry = {"id": v["id"], "version": a.get("versionString"), "platform": a.get("platform"),
                 "state": a.get("appVersionState") or a.get("appStoreState"), "created": (a.get("createdDate") or "")[:10],
                 "localizations": {}}
        for loc in client.paginate(f"/v1/appStoreVersions/{v['id']}/appStoreVersionLocalizations?limit=200"):
            la = loc.get("attributes") or {}
            entry["localizations"][la.get("locale")] = {k: la.get(k) or "" for k in ("keywords", "whatsNew", "promotionalText")}
        out["versions"].append(entry)
    newest = out["versions"][0]["localizations"] if out["versions"] else {}
    for locale in sorted(set(names) | set(newest)):
        out["locales"][locale] = dict(names.get(locale, {"name": "", "subtitle": ""}),
                                      keywords=(newest.get(locale) or {}).get("keywords", ""))
    return out


# ---------------------------------------------------------------- check (public search)

def check_term(term: str, country: str, app_id: Optional[str], get: Callable) -> dict:
    found = (get("search", {"term": term, "country": country, "entity": "software", "limit": 200}) or {}).get("results") or []
    ids = [str(r.get("trackId")) for r in found]
    rank = ids.index(str(app_id)) + 1 if app_id and str(app_id) in ids else None
    top = found[:10]
    term_words = {stem(w) for w in words(term)}
    in_name = sum(1 for r in top if term_words <= {stem(w) for w in words(r.get("trackName") or "")})
    counts = [r.get("userRatingCount") or 0 for r in top]
    return {"term": term, "country": country, "rank": rank, "results": len(found),
            "top10_with_term_in_name": in_name, "top10_median_ratings": statistics.median(counts) if counts else 0,
            "top": [{"name": r.get("trackName"), "id": r.get("trackId"), "ratings": r.get("userRatingCount") or 0,
                     "average": round(r.get("averageUserRating") or 0, 2), "price": r.get("formattedPrice")}
                    for r in found[:5]]}


def render_check(rows: List[dict]) -> List[str]:
    lines = ["# Keyword check (public App Store search, top 200)", "",
             "| Storefront | Term | You | Apps answering | Top 10 with the term in their name | Median ratings, top 10 | #1 |",
             "|---|---|---:|---:|---:|---:|---|"]
    for r in rows:
        if r.get("error"):
            lines.append(f"| {r['country'].upper()} | {r['term']} | error: {r['error']} | | | | |")
            continue
        first = r["top"][0] if r["top"] else {}
        lines.append(f"| {r['country'].upper()} | {r['term']} | {r['rank'] or '>200'} | "
                     f"{r['results']}{'+' if r['results'] >= 200 else ''} | {r['top10_with_term_in_name']}/10 | "
                     f"{r['top10_median_ratings']:,.0f} | {first.get('name', '—')} ({first.get('ratings', 0):,} ratings) |")
    lines += ["", "Apps answering is capped at 200 by Apple. A high median rating count in the top 10 means established "
                  "apps hold the term: harder to rank. Positions vary by device and account: compare over time.", ""]
    return lines
