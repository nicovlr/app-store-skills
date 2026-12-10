"""Network side: download what the report needs into the local data folder. GET only, except the two
explicit, user-approved writes at the bottom of this file."""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable, Dict, List, Optional

from . import analysis
from .client import APIError, Client, download

# Apple report name -> local folder
WANTED_REPORTS = {
    "App Downloads Standard": "downloads",
    "App Store Installation and Deletion Standard": "installs",
    "App Sessions Standard": "sessions",
    "App Crashes": "crashes",
    # Detailed variants name the referring app or website ("Source Info") but drop rows under 5
    "App Downloads Detailed": "downloads-detailed",
    "App Store Discovery and Engagement Detailed": "discovery-detailed",
}

Log = Callable[[str], None]


# ---------------------------------------------------------------- files

def ensure_dir(path: str) -> str:
    """Create the folder and any missing parent as owner-only (0700): the data is private business data."""
    missing, current = [], os.path.abspath(path)
    while not os.path.isdir(current):
        missing.append(current)
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    for folder in reversed(missing):
        try:
            os.mkdir(folder, 0o700)
        except FileExistsError:
            pass
    return path


def write_atomic(path: str, data: bytes) -> None:
    ensure_dir(os.path.dirname(path))
    tmp = path + ".part"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def write_json(path: str, value) -> None:
    write_atomic(path, (json.dumps(value, ensure_ascii=False, indent=1) + "\n").encode("utf-8"))


class DataError(ValueError):
    """A file in the data folder that cannot be read."""


def read_json(path: str, default=None):
    if not os.path.exists(path):
        return default
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, UnicodeDecodeError) as error:
        raise DataError(f"{path} is not valid JSON ({error}); delete it and run `fetch` again") from None


# ---------------------------------------------------------------- Sales reports

def sales_query(vendor: str, date: dt.date) -> str:
    return "/v1/salesReports?" + urllib.parse.urlencode({
        "filter[frequency]": "DAILY", "filter[reportType]": "SALES", "filter[reportSubType]": "SUMMARY",
        "filter[vendorNumber]": vendor, "filter[reportDate]": date.isoformat()})


def fetch_sales(cfg, client: Client, log: Log = print, now: Optional[dt.datetime] = None,
                days: Optional[int] = None) -> dict:
    """Daily SALES/SUMMARY reports (Pacific days, all apps of the account) -> <data>/_sales/<vendor>/<day>.tsv.
    A day without any sale for the whole account is stored as <day>.none so it is not asked again.
    `days` overrides the configured `sales_days` for this run (Apple keeps 365 days)."""
    if not cfg.vendor_number:
        log("sales: no vendor_number configured -> skipped")
        return {"status": "skipped"}
    folder = ensure_dir(cfg.sales_dir())
    last = analysis.pacific_yesterday(now)
    first = last - dt.timedelta(days=max(1, min(365, days or cfg.sales_days)) - 1)
    stats = {"status": "ok", "fetched": 0, "empty": 0, "not_yet": [], "missing": [], "last": last.isoformat()}
    for date in analysis.days_between(first, last):
        stem = os.path.join(folder, date.isoformat())
        if os.path.exists(stem + ".tsv") or os.path.exists(stem + ".none"):
            continue
        try:
            body = client.get(sales_query(cfg.vendor_number, date), accept="application/a-gzip", raw=True)
            write_atomic(stem + ".tsv", body)
            stats["fetched"] += 1
        except APIError as error:
            text = error.detail.lower()
            if error.code in (401, 403):
                log(f"sales: HTTP {error.code}: this key cannot read Sales reports (needs the Admin, Finance or "
                    "Sales role; an App Manager key gets 403) -> skipped")
                return {"status": "forbidden"}
            if error.code == 404 and "no sales" in text:
                write_atomic(stem + ".none", b"")
                stats["empty"] += 1
            elif error.code == 404 and date >= last - dt.timedelta(days=1):
                stats["not_yet"].append(date.isoformat())
            elif error.code in (400, 404):
                stats["missing"].append(date.isoformat())
                if len(stats["missing"]) == 1:
                    log(f"sales: {date}: {error}")
            else:
                raise
    log(f"sales: {stats['fetched']} new day(s), {stats['empty']} day(s) without any sale, data up to {last} "
        f"(Pacific)" + (f"; not published yet: {', '.join(stats['not_yet'])}" if stats["not_yet"] else "")
        + (f"; unavailable: {len(stats['missing'])} day(s)" if stats["missing"] else ""))
    return stats


# ---------------------------------------------------------------- Analytics Reports

def list_requests(client: Client, app_id: str) -> List[dict]:
    return [{"id": r["id"], "accessType": r["attributes"].get("accessType"),
             "stoppedDueToInactivity": r["attributes"].get("stoppedDueToInactivity")}
            for r in client.paginate(f"/v1/apps/{app_id}/analyticsReportRequests?limit=200")]


def pick_ongoing(requests: List[dict], preferred: Optional[str] = None) -> Optional[dict]:
    """An active ONGOING request (Apple stops a request nobody reads for a long time)."""
    usable = [r for r in requests if r.get("accessType") == "ONGOING" and not r.get("stoppedDueToInactivity")]
    for r in usable:
        if preferred and r["id"] == preferred:
            return r
    return usable[0] if usable else None


def wanted_reports(client: Client, request_id: str) -> Dict[str, str]:
    """{local folder: report id} for the reports this tool reads."""
    out = {}
    for report in client.paginate(f"/v1/analyticsReportRequests/{request_id}/reports?limit=200"):
        name = report["attributes"].get("name")
        if name in WANTED_REPORTS:
            out[WANTED_REPORTS[name]] = report["id"]
    return out


def instances(client: Client, report_id: str) -> List[dict]:
    return list(client.paginate(f"/v1/analyticsReports/{report_id}/instances?filter[granularity]=DAILY&limit=200"))


def merge_segments(parts: List[str]) -> bytes:
    """One report instance can be split into several segments: keep one header, concatenate the rows."""
    header, rows = None, []
    for part in parts:
        reader = list(csv.reader(io.StringIO(part.lstrip("﻿")), delimiter="\t"))
        if not reader:
            continue
        if header is None:
            header = reader[0]
        rows += [r for r in reader[1:] if r and r != header]
    out = io.StringIO()
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    if header:
        writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def find_request(cfg, client: Client, app) -> Optional[dict]:
    state = read_json(os.path.join(cfg.app_dir(app.app_id), "state.json"), {}) or {}
    request = pick_ongoing(list_requests(client, app.app_id), app.analytics_request_id or state.get("analytics_request_id"))
    if request:
        state["analytics_request_id"] = request["id"]
        write_json(os.path.join(ensure_dir(cfg.app_dir(app.app_id)), "state.json"), state)
    return request


def fetch_analytics(cfg, client: Client, app, log: Log = print) -> dict:
    try:
        request = find_request(cfg, client, app)
    except APIError as error:
        if error.code in (401, 403):
            log(f"analytics: HTTP {error.code}: this key cannot read Analytics Reports (needs the Admin role "
                "to create the request; Admin/Sales/Finance to read) -> skipped")
            return {"status": "forbidden"}
        raise
    if not request:
        log(f"analytics: no active ONGOING Analytics Report request for {app.label}. Creating one is a write in "
            f"App Store Connect: ask the user first, then run `create-request --app {app.app_id} --yes`. "
            "Apple produces the first files 1-2 days later.")
        return {"status": "no-request"}
    base = ensure_dir(os.path.join(cfg.app_dir(app.app_id), "analytics"))
    new, failed = 0, []
    reports = wanted_reports(client, request["id"])
    for folder, report_id in sorted(reports.items()):
        ensure_dir(os.path.join(base, folder))
        for instance in instances(client, report_id):
            processing = instance["attributes"].get("processingDate")
            if not processing:
                continue
            path = os.path.join(base, folder, processing + ".tsv")
            if os.path.exists(path):
                continue
            try:
                segments = list(client.paginate(f"/v1/analyticsReportInstances/{instance['id']}/segments?limit=200"))
                parts = [download(s["attributes"]["url"], s["attributes"].get("checksum")).decode("utf-8-sig")
                         for s in segments]
                write_atomic(path, merge_segments(parts))
                new += 1
            except (APIError, OSError) as error:
                failed.append(f"{folder}/{processing}: {error}")
    counts = {folder: len(os.listdir(os.path.join(base, folder))) for folder in sorted(reports)}
    log(f"analytics: {new} new file(s); files per report: "
        + ", ".join(f"{k} {v}" for k, v in counts.items())
        + (f"; failed: {'; '.join(failed[:3])}" if failed else ""))
    missing = sorted(set(WANTED_REPORTS.values()) - set(reports))
    if missing:
        log(f"analytics: not offered yet by Apple for this request: {', '.join(missing)}")
    return {"status": "ok", "new": new, "failed": failed, "counts": counts}


# ---------------------------------------------------------------- public iTunes Search API (no account)

def read_url_json(url: str, timeout: int = 60, attempts: int = 3, sleep=time.sleep):
    """GET a public Apple JSON endpoint (itunes.apple.com only). Retries on rate limiting (Apple answers
    403 or 429 when the roughly 20 calls a minute are exceeded)."""
    if not url.startswith("https://itunes.apple.com/"):
        raise ValueError("only itunes.apple.com is read without a key")
    req = urllib.request.Request(url, headers={"User-Agent": "app-store-skills/0.4"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as response:
                return json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            if error.code in (403, 429, 503) and attempt < attempts - 1:
                sleep(20 * (attempt + 1))
                continue
            raise


def itunes(path: str, params: dict, timeout: int = 60):
    return read_url_json("https://itunes.apple.com/" + path + "?" + urllib.parse.urlencode(params), timeout)


ICON_HOST = re.compile(r"^https://[a-z0-9-]+\.mzstatic\.com/")
ICON_LIMIT = 5_000_000


def read_url_bytes(url: str, timeout: int = 60) -> bytes:
    """GET an image from Apple's public image host (the App Store icon), at most ICON_LIMIT bytes."""
    if not ICON_HOST.match(url):
        raise ValueError("only Apple's image host (mzstatic.com) is read for the icon")
    req = urllib.request.Request(url, headers={"User-Agent": "app-store-skills/0.4"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read(ICON_LIMIT + 1)


def icon_url(artwork: str, size: int = 1024) -> str:
    """The lookup gives the icon as .../512x512bb.jpg; Apple's image host serves any size, and PNG."""
    return re.sub(r"/\d+x\d+bb\.(jpg|png)$", f"/{size}x{size}bb.png", artwork)


def image_kind(data: bytes) -> Optional[str]:
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    return None


def fetch_icon(cfg, app, artwork: str, get=read_url_bytes) -> Optional[str]:
    """Save the App Store icon as <app dir>/icon.png (or .jpg) for the Wrapped. None when it cannot be read."""
    for url in dict.fromkeys([icon_url(artwork), artwork]):
        try:
            data = get(url)
        except Exception:   # network, wrong host: try the next size, then give up quietly
            continue
        kind = image_kind(data)
        if kind and len(data) <= ICON_LIMIT:
            folder = cfg.app_dir(app.app_id)
            path = os.path.join(folder, "icon." + kind)
            write_atomic(path, data)
            other = os.path.join(folder, "icon." + ("jpg" if kind == "png" else "png"))
            if os.path.exists(other):
                os.remove(other)
            return path
    return None


SHOTS = 3                  # App Store screenshots kept for the Wrapped's opening hand of cards and its personality


def shot_url(url: str, width: int = 900) -> str:
    """The lookup gives screenshots as thumbnails (.../392x696bb.jpg); Apple's image host serves any width, so ask
    for one as wide as the story draws them, keeping the proportions."""
    m = re.search(r"/(\d+)x(\d+)(bb|w)?\.(jpg|png)$", url)
    if not m or int(m.group(1)) >= width:
        return url
    # "bb" fits the image in the box: a box three times as tall as wide makes the width the limit
    return url[:m.start()] + f"/{width}x{width * 3}bb.{m.group(4)}"


def fetch_screenshots(cfg, app, urls: List[str], get=read_url_bytes) -> List[str]:
    """Save the first App Store screenshots of the public lookup (the same request as the icon) as
    <app dir>/shot-1.jpg ... for the Wrapped, at 900 px wide when Apple serves that size. Older ones are removed;
    one that cannot be read is skipped."""
    folder = cfg.app_dir(app.app_id)
    saved = []
    for url in urls[:SHOTS]:
        data = b""
        for candidate in dict.fromkeys((shot_url(url), url)):
            try:
                data = get(candidate)
            except Exception:   # network, wrong host: try the thumbnail, then skip it
                data = b""
            if image_kind(data):
                break
        if not image_kind(data):
            continue
        kind = image_kind(data)
        if kind and len(data) <= ICON_LIMIT:
            path = os.path.join(folder, f"shot-{len(saved) + 1}.{kind}")
            write_atomic(path, data)
            saved.append(path)
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if re.fullmatch(r"shot-\d+\.(png|jpg)", name) and os.path.join(folder, name) not in saved:
            os.remove(os.path.join(folder, name))
    return saved


def rank_of(app_id: str, results: List[dict]) -> Optional[int]:
    ids = [str(r.get("trackId")) for r in results]
    return ids.index(str(app_id)) + 1 if str(app_id) in ids else None


def fetch_ranks(cfg, app, log: Log = print, today: Optional[str] = None, sleep=time.sleep, get=itunes,
                get_bytes=read_url_bytes) -> dict:
    """Keyword positions (top 200 of the public search, per storefront), rating counts per storefront, and the
    App Store icon and first screenshots (for the Wrapped), from the same public lookup."""
    from .config import DEFAULT_RATING_STOREFRONTS
    today = today or dt.date.today().isoformat()
    out = {"date": today, "keywords": {}, "ratings": {}}
    for country, terms in app.keywords.items():
        for term in terms:
            key = f"{country}:{term}"
            try:
                found = get("search", {"term": term, "country": country, "entity": "software", "limit": 200})
                out["keywords"][key] = rank_of(app.app_id, found.get("results") or [])
            except Exception as error:   # network, quota: note it and go on
                out["keywords"][key] = f"error: {type(error).__name__}"
            sleep(cfg.itunes_delay)
    storefronts = app.rating_storefronts or sorted(set(app.keywords) | set(DEFAULT_RATING_STOREFRONTS))
    shots: List[str] = []
    for country in storefronts:
        try:
            result = (get("lookup", {"id": app.app_id, "country": country}).get("results") or [{}])[0]
            if result.get("releaseDate"):   # the date it reached each storefront: keep the earliest
                out["released"] = min(out.get("released") or "9999", result["releaseDate"][:10])
            if result.get("userRatingCount"):
                out["ratings"][country] = [result["userRatingCount"], round(result.get("averageUserRating") or 0, 2)]
            out["artwork"] = out.get("artwork") or result.get("artworkUrl512") or result.get("artworkUrl100")
            shots = shots or [u for u in (result.get("screenshotUrls") or result.get("ipadScreenshotUrls") or [])
                              if isinstance(u, str)]
        except Exception:
            pass
        sleep(cfg.itunes_delay)
    if not out.get("artwork"):
        out.pop("artwork", None)
    elif not fetch_icon(cfg, app, out["artwork"], get_bytes):
        log("ranks: the App Store icon could not be saved (the Wrapped shows the app name only)")
    if shots:   # public images, from the same lookup: the Wrapped deals them as cards; without them, colour cards
        fetch_screenshots(cfg, app, shots, get_bytes)
    write_json(os.path.join(ensure_dir(os.path.join(cfg.app_dir(app.app_id), "ranks")), today + ".json"), out)
    ranked = sum(1 for v in out["keywords"].values() if isinstance(v, int))
    log(f"ranks: in the top 200 for {ranked}/{len(out['keywords'])} tracked keyword(s); "
        f"ratings found in {len(out['ratings'])} storefront(s)")
    return out


# ---------------------------------------------------------------- reviews, versions, app info

def fetch_reviews(cfg, client: Client, app, log: Log = print, max_pages: int = 5) -> List[dict]:
    url = (f"/v1/apps/{app.app_id}/customerReviews?sort=-createdDate&limit=200&include=response"
           "&fields[customerReviews]=rating,title,body,createdDate,territory,response")
    reviews, pages = [], 0
    while url and pages < max_pages:
        page = client.get(url)
        for item in page.get("data") or []:
            attrs = item.get("attributes") or {}
            response = ((item.get("relationships") or {}).get("response") or {}).get("data")
            reviews.append({"id": item["id"], "date": (attrs.get("createdDate") or "")[:10],
                            "territory": attrs.get("territory"), "rating": attrs.get("rating"),
                            "title": attrs.get("title"), "body": attrs.get("body"), "answered": bool(response)})
        url = (page.get("links") or {}).get("next")
        pages += 1
    write_json(os.path.join(ensure_dir(cfg.app_dir(app.app_id)), "reviews.json"), reviews)
    log(f"reviews: {len(reviews)} written review(s), {sum(not r['answered'] for r in reviews)} without a reply")
    return reviews


def fetch_versions(cfg, client: Client, app, log: Log = print) -> List[dict]:
    page = client.get(f"/v1/apps/{app.app_id}/appStoreVersions?limit=10")
    versions = []
    for v in page.get("data") or []:
        a = v.get("attributes") or {}
        versions.append({"version": a.get("versionString"), "platform": a.get("platform"),
                         "state": a.get("appVersionState") or a.get("appStoreState"),
                         "created": (a.get("createdDate") or "")[:10]})
    versions.sort(key=lambda v: v["created"] or "", reverse=True)
    write_json(os.path.join(ensure_dir(cfg.app_dir(app.app_id)), "versions.json"), versions)
    if versions:
        log(f"versions: latest {versions[0]['version']} ({versions[0]['state']})")
    return versions


def fetch_app_info(cfg, client: Client, app) -> dict:
    data = client.get(f"/v1/apps/{app.app_id}?fields[apps]=name,bundleId,sku").get("data") or {}
    info = {"name": (data.get("attributes") or {}).get("name"), "bundleId": (data.get("attributes") or {}).get("bundleId")}
    write_json(os.path.join(ensure_dir(cfg.app_dir(app.app_id)), "app.json"), info)
    return info


# ---------------------------------------------------------------- the only two writes (explicit approval required)

def create_request_body(app_id: str) -> dict:
    return {"data": {"type": "analyticsReportRequests", "attributes": {"accessType": "ONGOING"},
                     "relationships": {"app": {"data": {"type": "apps", "id": str(app_id)}}}}}


def create_request(client: Client, app_id: str) -> str:
    """POST an ONGOING analyticsReportRequest. Only called by `create-request --yes`."""
    result = client.request("/v1/analyticsReportRequests", method="POST", body=create_request_body(app_id),
                            allow_write=True)
    return result["data"]["id"]


def reply_body(review_id: str, text: str) -> dict:
    return {"data": {"type": "customerReviewResponses", "attributes": {"responseBody": text},
                     "relationships": {"review": {"data": {"type": "customerReviews", "id": str(review_id)}}}}}


def post_reply(client: Client, review_id: str, text: str) -> str:
    """POST a public reply to a customer review. Only called by `reply --yes` after the user approved the exact text."""
    result = client.request("/v1/customerReviewResponses", method="POST", body=reply_body(review_id, text),
                            allow_write=True)
    return result["data"]["id"]
