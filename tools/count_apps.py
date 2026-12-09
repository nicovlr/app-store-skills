#!/usr/bin/env python3
"""Count the distinct App Store apps that answer a set of searches, across storefronts.

Used for the "how crowded is my niche?" figure in the README. Public iTunes Search API only, no account.

Method (reproducible):
1. Run every query in every storefront (Apple returns at most 200 results per query).
2. Merge the results by trackId (the App Store id), so an app found 30 times counts once.
3. Read the app NAMES, two ways:
   - "cleaning word": the name contains clean, cleaner, cleanup, declutter, nettoyer, aufräumen, limpiar,
     pulire, limpar, 整理, 정리... or a delete/duplicate word next to a photo or video word.
   - "photo or storage cleaner" (the figure quoted): the name says WHAT it cleans: a cleaning word next to a
     photo, video, gallery, storage, space or phone word, or a delete/duplicate word next to a photo or video
     word. Names about speakers, mail, objects in a photo, watermarks or photo recovery are left out.
   An app whose name says only "Boost Cleaner" is not counted, so the second figure is the cautious one.

Because of the 200-result cap per query and the name-only reading, both numbers are lower bounds.

    python3 -I tools/count_apps.py --out docs/market/photo-cleaners.csv
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ENGLISH = ["photo cleaner", "clean photos", "camera roll cleaner", "delete photos", "duplicate photos",
           "storage cleaner", "phone cleaner", "swipe photos"]
LOCAL = {"fr": ["nettoyer photos", "supprimer photos"], "de": ["fotos löschen", "fotos aufräumen"],
         "es": ["limpiar fotos", "borrar fotos"], "it": ["pulire foto", "cancellare foto"],
         "br": ["limpar fotos", "apagar fotos"], "mx": ["limpiar fotos", "borrar fotos"],
         "jp": ["写真 整理", "写真 削除"], "kr": ["사진 정리", "사진 삭제"]}
COUNTRIES = ["us", "gb", "ca", "au", "in", "fr", "de", "es", "it", "br", "mx", "jp", "kr"]



def fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").lower()
    return "".join(c for c in text if not unicodedata.combining(c))


def _re(pattern: str):
    # Fold the pattern like the names, so accents, Hangul and kana compare the same way on both sides
    return re.compile(fold(pattern))


CLEAN = _re(r"clean|declutter|nettoy|aufräum|aufraeum|bereinig|ausmist|limpi|limpa|pulizi|pulire|整理|정리|清理|断捨離")
REMOVE = _re(r"delete|remove|duplicate|similar|supprim|doublon|lösch|loesch|duplikat|doppelt|borra|elimin|apag|"
             r"cancell|削除|삭제")
MEDIA = _re(r"photo|foto|picture|pics?\b|image|gallery|galer|camera roll|pellicule|video|album|screenshot|"
            r"写真|사진|照片|スクショ")
STORAGE = _re(r"storage|space|stockage|speicher|espacio|armazen|spazio|memory|mémoire|容量|용량|phone|iphone|ipad|"
              r"telefon|handy|celular")
OFF_TOPIC = _re(r"speaker|water|eject|watermark|filigrane|retouch|object|background|\bbg\b|eraser|borrador|"
                r"enhanc|editor|\bedit\b|recover|récupér|recuper|wiederherstell|restore|vpn|mail|inbox|audio|"
                r"sound|\bcar\b|pool|house|home|laundry|\bair\b|收納")


def cleaning_word(name: str) -> bool:
    n = fold(name)
    return bool(CLEAN.search(n) or (REMOVE.search(n) and MEDIA.search(n)))


def photo_or_storage_cleaner(name: str) -> bool:
    n = fold(name)
    if OFF_TOPIC.search(n):
        return False
    if CLEAN.search(n) and (MEDIA.search(n) or STORAGE.search(n)):
        return True
    return bool(REMOVE.search(n) and MEDIA.search(n))


def search(term: str, country: str, attempts: int = 4) -> list:
    url = "https://itunes.apple.com/search?" + urllib.parse.urlencode(
        {"term": term, "country": country, "entity": "software", "limit": 200})
    req = urllib.request.Request(url, headers={"User-Agent": "app-store-skills-market-count/0.2"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read()).get("results") or []
        except urllib.error.HTTPError as e:
            if e.code in (403, 429, 503) and attempt < attempts - 1:
                time.sleep(30 * (attempt + 1))
                continue
            raise
    return []


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--out", help="CSV of the apps kept (id, name, seller, first storefront, queries)")
    p.add_argument("--delay", type=float, default=3.2, help="seconds between calls (Apple: about 20 a minute)")
    args = p.parse_args()
    apps, calls = {}, 0
    plan = [(c, q) for c in COUNTRIES for q in ENGLISH + LOCAL.get(c, [])]
    for country, query in plan:
        try:
            results = search(query, country)
        except Exception as error:
            print(f"{country} '{query}': {error}", file=sys.stderr)
            results = []
        calls += 1
        for r in results:
            if r.get("kind") not in (None, "software") and r.get("wrapperType") != "software":
                continue
            item = apps.setdefault(r["trackId"], {"id": r["trackId"], "name": r.get("trackName", ""),
                                                  "seller": r.get("sellerName", ""), "country": country,
                                                  "released": (r.get("releaseDate") or "")[:10], "hits": 0})
            item["hits"] += 1
        time.sleep(args.delay)
        if calls % 20 == 0:
            print(f"{calls}/{len(plan)} calls, {len(apps)} distinct apps so far", file=sys.stderr)
    kept = [a for a in apps.values() if cleaning_word(a["name"])]
    for a in kept:
        a["photo_or_storage_cleaner"] = photo_or_storage_cleaner(a["name"])
    strict = [a for a in kept if a["photo_or_storage_cleaner"]]
    year = str(dt.date.today().year)
    summary = {"date": dt.date.today().isoformat(), "queries": len(ENGLISH) + sum(map(len, LOCAL.values())),
               "storefronts": len(COUNTRIES), "calls": calls, "distinct_apps_returned": len(apps),
               "cleaning_word_in_name": len(kept),
               "photo_or_storage_cleaners": len(strict),
               "photo_or_storage_cleaners_released_this_year": sum(1 for a in strict if a["released"].startswith(year)),
               "photo_or_storage_cleaners_released_since_2024": sum(1 for a in strict if a["released"] >= "2024-01-01")}
    print(json.dumps(summary, indent=1, ensure_ascii=False))
    if args.out:
        with open(args.out, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["app_id", "name", "seller", "first_storefront", "released", "times_found",
                        "photo_or_storage_cleaner"])
            for a in sorted(kept, key=lambda a: (-a["hits"], a["name"].lower())):
                w.writerow([a["id"], a["name"], a["seller"], a["country"], a["released"], a["hits"],
                            "yes" if a["photo_or_storage_cleaner"] else "no"])
        with open(args.out.rsplit(".", 1)[0] + ".json", "w", encoding="utf-8") as f:
            json.dump(summary, f, indent=1, ensure_ascii=False)
            f.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
