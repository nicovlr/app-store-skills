"""Reviews: your own (App Store Connect API, complete, with reply status) and anyone's public ones
(Apple's public customer-reviews feed: the 500 most recent per storefront, with the app version).

`themes` is a first pass only: it flags reviews that mention common complaint words in a few languages,
so Claude knows where to look. Claude still reads the reviews before naming a theme.
"""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Callable, Dict, List, Optional

FEED = "https://itunes.apple.com/{country}/rss/customerreviews/page={page}/id={app_id}/sortby=mostrecent/json"

# theme -> words (lower case). Short words are matched as whole words, longer ones as prefixes.
THEMES: Dict[str, List[str]] = {
    "crashes and bugs": [
        "crash", "bug", "freez", "glitch", "broken", "doesn't work", "does not work", "not working", "won't open",
        "plante", "bugué", "ne marche pas", "ne fonctionne pas", "absturz", "stürzt", "funktioniert nicht",
        "se cierra", "no funciona", "non funziona", "si blocca", "trava", "não funciona", "fecha sozinho",
    ],
    "price, subscription, paywall": [
        "subscription", "subscribe", "paywall", "expensive", "overpriced", "price", "trial", "refund", "pay to",
        "abonnement", "payant", "trop cher", "teuer", "kostenpflichtig", "suscripción", "caro", "abbonamento",
        "costoso", "assinatura", "pagar",
    ],
    "ads": [
        "ads", "advert", "commercials", "pub", "pubs", "publicité", "werbung", "anuncio", "anuncios", "publicidad",
        "pubblicità", "anúncio", "anúncios",
    ],
    "speed and battery": [
        "slow", "laggy", "lag", "battery", "lent", "lente", "rame", "langsam", "akku", "lento", "batería", "batteria",
        "bateria",
    ],
    "lost data, sync, backup": [
        "lost", "deleted all", "sync", "backup", "restore", "perdu", "supprimé tout", "verloren", "gelöscht",
        "perdido", "perdí", "perso", "sincroniz",
    ],
    "account and login": [
        "login", "log in", "sign in", "sign-in", "password", "account", "connexion", "compte", "mot de passe",
        "anmeld", "konto", "passwort", "cuenta", "contraseña", "accesso", "conta", "senha",
    ],
    "privacy and permissions": [
        "privacy", "permission", "full access", "tracking", "spyware", "confidentialité", "autorisation",
        "datenschutz", "berechtigung", "privacidad", "permiso", "privacy", "permesso", "privacidade",
    ],
    "missing feature, request": [
        "wish", "please add", "would be nice", "would love", "should add", "feature request", "option to",
        "j'aimerais", "il manque", "manque", "serait bien", "wäre schön", "bitte", "fehlt", "ojalá",
        "me gustaría", "falta", "vorrei", "manca", "gostaria", "deveria",
    ],
    "confusing to use": [
        "confus", "hard to", "difficult", "unclear", "not intuitive", "complicated", "compliqué", "pas intuitif",
        "kompliziert", "verwirrend", "difícil", "complicado", "complicato", "difficile",
    ],
}


def _pattern(word: str) -> re.Pattern:
    escaped = re.escape(word)
    if len(word) <= 4 and " " not in word:
        return re.compile(rf"(?<![\w]){escaped}(?![\w])", re.IGNORECASE)
    return re.compile(rf"(?<![\w]){escaped}", re.IGNORECASE)


PATTERNS = {theme: [_pattern(w) for w in words] for theme, words in THEMES.items()}


NEGATION = re.compile(r"(?:\b(?:no|not|zero|without|free of|sans|aucune?|pas de|ohne|keine?|sin|ningún|ninguna|"
                      r"senza|nessuna?|sem|nenhuma?)\b)[\s\w'’-]{0,12}$", re.IGNORECASE)


def _hit(pattern: re.Pattern, text: str) -> bool:
    """A match that is not negated just before ("no ads", "sans pub", "ohne Werbung" are praise)."""
    for m in pattern.finditer(text):
        if not NEGATION.search(text[max(0, m.start() - 24):m.start()]):
            return True
    return False


def themes_of(text: str) -> List[str]:
    return [theme for theme, patterns in PATTERNS.items() if any(_hit(p, text or "") for p in patterns)]


def theme_table(reviews: List[dict], max_rating: int = 5) -> List[dict]:
    """One row per theme: reviews mentioning it, their share, average rating, review ids (newest first)."""
    picked = [r for r in reviews if (r.get("rating") or 0) <= max_rating]
    by_theme: Dict[str, List[dict]] = defaultdict(list)
    for r in picked:
        for theme in themes_of(f"{r.get('title') or ''} {r.get('body') or ''}"):
            by_theme[theme].append(r)
    rows = []
    for theme, items in by_theme.items():
        ratings = [i.get("rating") or 0 for i in items]
        rows.append({"theme": theme, "reviews": len(items), "share": len(items) / len(picked) if picked else 0,
                     "average_rating": sum(ratings) / len(ratings), "ids": [i["id"] for i in items][:12]})
    rows.sort(key=lambda r: (-r["reviews"], r["average_rating"]))
    return rows


def rating_split(reviews: List[dict]) -> Counter:
    return Counter(int(r.get("rating") or 0) for r in reviews)


# ---------------------------------------------------------------- public feed

def parse_feed(payload: dict) -> List[dict]:
    entries = (payload.get("feed") or {}).get("entry") or []
    if isinstance(entries, dict):
        entries = [entries]
    out = []
    for e in entries:
        if "im:rating" not in e:      # older feeds put the app itself first
            continue
        out.append({
            "id": (e.get("id") or {}).get("label"),
            "date": ((e.get("updated") or {}).get("label") or "")[:10],
            "rating": int((e.get("im:rating") or {}).get("label") or 0),
            "version": (e.get("im:version") or {}).get("label"),
            "title": (e.get("title") or {}).get("label") or "",
            "body": (e.get("content") or {}).get("label") or "",
        })
    return out


def public_reviews(app_id: str, country: str, get_json: Callable[[str], dict], pages: int = 10) -> List[dict]:
    """Most recent public reviews of any app in one storefront (Apple serves at most 10 pages of 50)."""
    out, seen = [], set()
    for page in range(1, max(1, min(pages, 10)) + 1):
        try:
            items = parse_feed(get_json(FEED.format(country=country, page=page, app_id=app_id)))
        except Exception:
            break
        fresh = [i for i in items if i["id"] not in seen]
        if not fresh:
            break
        for i in fresh:
            i["territory"] = country.upper()
            seen.add(i["id"])
        out += fresh
    return out


# ---------------------------------------------------------------- rendering

def clip(text: Optional[str], limit: int = 300) -> str:
    text = " ".join((text or "").split())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def render(title: str, reviews: List[dict], max_rating: int = 3, show: int = 40, own: bool = False) -> List[str]:
    lines = [f"# {title}", ""]
    if not reviews:
        return lines + ["No written review found.", ""]
    split = rating_split(reviews)
    avg = sum(k * v for k, v in split.items()) / sum(split.values())
    dates = sorted(r["date"] for r in reviews if r.get("date"))
    lines += [f"{len(reviews)} written review(s)" + (f", {dates[0]} to {dates[-1]}" if dates else "")
              + f", average {avg:.2f}★. Stars: " + ", ".join(f"{k}★ {split.get(k, 0)}" for k in (5, 4, 3, 2, 1)), ""]
    if own:
        pending = [r for r in reviews if not r.get("answered")]
        lines += [f"Without a reply: {len(pending)}.", ""]
    low = [r for r in reviews if (r.get("rating") or 0) <= max_rating]
    table = theme_table(reviews, max_rating)
    lines += [f"## Complaint signals in {len(low)} review(s) of {max_rating}★ or less", ""]
    if table:
        lines += ["| Theme (keyword match, check by reading) | Reviews | Share | Avg ★ | Review ids |", "|---|---:|---:|---:|---|"]
        for row in table:
            lines.append(f"| {row['theme']} | {row['reviews']} | {row['share'] * 100:.0f} % | {row['average_rating']:.1f} | "
                         + ", ".join(f"`{i}`" for i in row["ids"][:6]) + " |")
        lines += ["", "Keyword matching misses sarcasm, other languages and new problems: read the reviews below before "
                      "naming a theme.", ""]
    else:
        lines += ["No known complaint keyword matched.", ""]
    ordered = sorted(reviews, key=lambda r: (r.get("answered", False), r.get("rating") or 0, r.get("date") or ""))
    if own:
        ordered = sorted(reviews, key=lambda r: (r.get("answered", False), -(int((r.get("date") or "0").replace("-", "")))))
    lines += ["## Reviews" + (" (no reply first)" if own else f" ({max_rating}★ or less first)"), ""]
    for r in ordered[:show]:
        flag = "" if not own else (" · replied" if r.get("answered") else " · **no reply**")
        version = f" · v{r['version']}" if r.get("version") else ""
        lines.append(f"- `{r.get('id', '?')}` {r.get('date', '')} {r.get('territory') or ''} {r.get('rating')}★{version}{flag} "
                     f"\"{clip(r.get('title'), 80)}\": {clip(r.get('body'))}")
    lines.append("")
    return lines
