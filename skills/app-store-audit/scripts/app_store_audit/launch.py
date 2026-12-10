"""Launch posts: verified facts about an app (public lookup API, plus the local audit in percentages)
and a post-length checker that counts like X does (URLs = 23, CJK and emoji = 2)."""
from __future__ import annotations

import re
import unicodedata
from typing import Callable, Dict, List, Optional

X_LIMIT = 280
URL_WEIGHT = 23
# twitter-text v3: code points in these ranges weigh 1, everything else 2
LIGHT = [(0x0000, 0x10FF), (0x2000, 0x200D), (0x2010, 0x201F), (0x2032, 0x2037)]
URL = re.compile(
    r"(?:https?://[^\s<>\"']+)|(?:(?<![\w@.])(?:[a-z0-9-]+\.)+(?:com|org|net|io|dev|app|ai|co|me|sh|so|xyz|fr|de|uk|"
    r"ly|gg|tv|to|link|page|site|tech|news|blog)(?:/[^\s<>\"']*)?)", re.IGNORECASE)
TRAILING = ".,;:!?)]}'\""


def _is_emoji(cp: int) -> bool:
    return (0x1F000 <= cp <= 0x1FAFF or 0x2600 <= cp <= 0x27BF or 0x2B00 <= cp <= 0x2BFF
            or 0x1F1E6 <= cp <= 0x1F1FF or 0xE0020 <= cp <= 0xE007F)


def _joiner(cp: int) -> bool:
    return cp in (0x200D, 0xFE0F, 0xFE0E, 0x20E3) or 0x1F3FB <= cp <= 0x1F3FF or 0xE0020 <= cp <= 0xE007F


def _weight_plain(text: str) -> int:
    total, i, cps = 0, 0, [ord(c) for c in text]
    while i < len(cps):
        cp = cps[i]
        keycap = cps[i + 1:i + 2] == [0x20E3] or cps[i + 1:i + 3] == [0xFE0F, 0x20E3]
        if keycap and (0x30 <= cp <= 0x39 or cp in (0x23, 0x2A)):      # #️⃣ 1️⃣ *️⃣: one emoji, weight 2
            total += 2
            i += 2 if cps[i + 1] == 0x20E3 else 3
            continue
        if _is_emoji(cp):
            total += 2
            i += 1
            while i < len(cps) and (_joiner(cps[i]) or (i > 0 and cps[i - 1] == 0x200D and _is_emoji(cps[i]))
                                    or (0x1F1E6 <= cp <= 0x1F1FF and 0x1F1E6 <= cps[i] <= 0x1F1FF and cps[i] != cp)):
                i += 1
            continue
        if _joiner(cp):
            i += 1
            continue
        total += 1 if any(lo <= cp <= hi for lo, hi in LIGHT) else 2
        i += 1
    return total


def x_length(text: str) -> int:
    """Weighted length of a post as X counts it (NFC, URLs count 23 whatever their length)."""
    text = unicodedata.normalize("NFC", text or "")
    total, last = 0, 0
    for m in URL.finditer(text):
        url = m.group(0).rstrip(TRAILING)
        start, end = m.start(), m.start() + len(url)
        total += _weight_plain(text[last:start]) + URL_WEIGHT
        last = end
    return total + _weight_plain(text[last:])


def split_posts(text: str) -> List[str]:
    """A thread file: posts separated by a line holding only `---`."""
    parts = re.split(r"^\s*---\s*$", text or "", flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def check_posts(text: str, limit: int = X_LIMIT) -> List[dict]:
    return [{"post": i + 1, "length": x_length(p), "limit": limit, "ok": x_length(p) <= limit, "text": p}
            for i, p in enumerate(split_posts(text))]


# ---------------------------------------------------------------- facts

def facts(app_id: str, country: str, get: Callable) -> Optional[dict]:
    results = (get("lookup", {"id": app_id, "country": country}) or {}).get("results") or []
    if not results:
        return None
    r = results[0]
    devices = sorted({("iPad" if "iPad" in d else "Mac" if "Mac" in d else "Vision" if "Vision" in d else
                       "Watch" if "Watch" in d else "iPhone") for d in r.get("supportedDevices") or []})
    return {
        "name": r.get("trackName"), "seller": r.get("sellerName"), "url": (r.get("trackViewUrl") or "").split("?")[0],
        "price": r.get("formattedPrice"), "genre": r.get("primaryGenreName"), "version": r.get("version"),
        "released": (r.get("releaseDate") or "")[:10], "updated": (r.get("currentVersionReleaseDate") or "")[:10],
        "minimum_os": r.get("minimumOsVersion"),
        "size_mb": round(int(r.get("fileSizeBytes") or 0) / 1e6, 1),
        "languages": len(r.get("languageCodesISO2A") or []), "devices": devices,
        "average_rating": round(r.get("averageUserRating") or 0, 2), "rating_count": r.get("userRatingCount") or 0,
        "age_rating": r.get("contentAdvisoryRating"),
        "description_start": " ".join((r.get("description") or "").split())[:500],
        "release_notes": " ".join((r.get("releaseNotes") or "").split())[:500],
    }


def audit_percentages(cfg, app) -> Dict[str, str]:
    """The local audit in shareable form: percentages, shares and changes, never counts."""
    from . import wrapped
    card = wrapped.card_data(cfg, app, days=30)
    out = {}
    if card.get("headline"):
        out["headline"] = f"{card['headline']['value']} {card['headline']['text']} {card['headline']['sub']}".strip()
    for tile in card.get("tiles", []):
        out[tile["label"]] = tile["value"]
    for s in card.get("sources", []):
        out[f"source: {s['label']}"] = wrapped.fmt_pct(s["share"] * 100)
    if card.get("end"):
        out["period"] = f"{card['start']} to {card['end']} ({card['clock']} days)"
    return out
