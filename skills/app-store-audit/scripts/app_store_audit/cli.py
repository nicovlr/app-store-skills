"""Command line: init, setup, fetch, report, chart (read-only) and create-request, reply (writes, need --yes)."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import sys
import time
import webbrowser
from pathlib import Path
from typing import List

from . import __version__, analysis, config, fetch, report
from . import keywords as kw, launch, notes, referrers, reviews, wrapped
from .client import APIError, Client, SigningError

OK, WARN, FAIL, TODO = "OK  ", "WARN", "FAIL", "TODO"


def say(status: str, text: str) -> None:
    print(f"[{status}] {text}")


def client_for(cfg, kind: str = "default") -> Client:
    key_id, key_path = cfg.key(kind)
    if not (cfg.issuer_id and key_id and key_path):
        raise config.ConfigError("issuer_id and key_id are required (config file or ASC_ISSUER_ID / ASC_KEY_ID)")
    return Client(cfg.issuer_id, key_id, key_path)


# ---------------------------------------------------------------- setup

def cmd_setup(cfg, args) -> int:
    failures = 0
    say(OK if sys.version_info >= (3, 9) else FAIL, f"Python {sys.version.split()[0]} (3.9+ needed)")
    if not shutil.which("openssl"):
        say(FAIL, "openssl not found on PATH (needed to sign API tokens)")
        return 1
    say(OK, "openssl found")
    if cfg.file_found:
        say(OK if not config.loose_permissions(cfg.path) else WARN,
            f"config file {cfg.path}" + (" is readable by other users: chmod 600 it" if config.loose_permissions(cfg.path) else ""))
    else:
        say(WARN, f"no config file at {cfg.path}; using environment variables only "
                  "(run `init` to write a template)")
    if not cfg.issuer_id or not cfg.key_id:
        say(FAIL, "issuer_id and key_id are missing (see references/setup-keys.md)")
        return 1
    say(OK, f"issuer id {config.mask(cfg.issuer_id, 4)}, key {cfg.key_id}"
        + (f", reports key {cfg.reports_key_id}" if cfg.reports_key_id else " (also used for reports)"))
    for kind in ("default", "reports") if cfg.reports_key_id else ("default",):
        key_id, path = cfg.key(kind)
        if not os.path.isfile(path):
            say(FAIL, f"{kind} key file not found: {path}")
            failures += 1
        elif not os.access(path, os.R_OK):
            say(FAIL, f"{kind} key file not readable: {path}")
            failures += 1
        else:
            say(OK if not config.loose_permissions(path) else WARN, f"{kind} key file present ({os.path.basename(path)})"
                + (", readable by other users: chmod 600 it" if config.loose_permissions(path) else ""))
    if failures:
        return 1

    main = client_for(cfg, "default")
    try:
        visible = {a["id"]: (a.get("attributes") or {}).get("name") for a in main.paginate("/v1/apps?limit=200&fields[apps]=name")}
        say(OK, f"API key works: {len(visible)} app(s) visible")
    except SigningError as error:
        say(FAIL, str(error))
        return 1
    except APIError as error:
        hint = {401: "issuer id, key id and .p8 file do not match, the key was revoked, or the clock is off"}.get(error.code, "")
        say(FAIL, f"App Store Connect refused the key: {error} {hint}")
        return 1
    if not cfg.apps:
        say(TODO, "no app in the config. Apps this key can see (add the right one to \"apps\"):")
        for app_id, name in sorted(visible.items(), key=lambda kv: kv[1] or ""):
            print(f"       {app_id}  {name}")
        return 1
    apps = cfg.find_app(args.app)
    for app in apps:
        if app.app_id in visible:
            say(OK, f"app {app.app_id} found: {visible[app.app_id]}")
        else:
            say(FAIL, f"app {app.app_id} is not visible with this key (wrong id, or the key is limited to other apps)")
            failures += 1

    reports_client = client_for(cfg, "reports")
    if not cfg.vendor_number:
        say(WARN, "no vendor_number: Sales reports skipped (find it in App Store Connect > Payments and Financial Reports)")
    else:
        probe = analysis.pacific_yesterday() - dt.timedelta(days=3)
        try:
            reports_client.get(fetch.sales_query(cfg.vendor_number, probe), accept="application/a-gzip", raw=True)
            say(OK, f"Sales reports readable (vendor number {config.mask(cfg.vendor_number)})")
        except APIError as error:
            if error.code == 404 and "no sales" in error.detail.lower():
                say(OK, f"Sales reports readable (vendor number {config.mask(cfg.vendor_number)}; no sale on {probe})")
            elif error.code in (401, 403):
                say(FAIL, "the reports key cannot read Sales reports (403): it needs the Admin, Finance or Sales role. "
                          "An App Manager key is not enough; add a second key as reports_key_id.")
                failures += 1
            else:
                say(FAIL, f"Sales reports: {error} (check the vendor number)")
                failures += 1

    for app in apps:
        try:
            request = fetch.find_request(cfg, reports_client, app)
        except APIError as error:
            say(FAIL, f"{app.app_id}: Analytics Reports not readable with the reports key ({error}). "
                      "Creating and reading them needs an Admin key.")
            failures += 1
            continue
        if not request:
            say(TODO, f"{app.app_id}: no active ONGOING Analytics Report request. Creating one is a WRITE in App Store "
                      f"Connect: ask the user, then run `create-request --app {app.app_id} --yes`.")
            continue
        say(OK, f"{app.app_id}: ONGOING Analytics Report request found ({config.mask(request['id'], 4)})")
        try:
            reports = fetch.wanted_reports(reports_client, request["id"])
            counts = {folder: len(fetch.instances(reports_client, rid)) for folder, rid in sorted(reports.items())}
            say(OK, f"{app.app_id}: daily files available at Apple: "
                + ", ".join(f"{k} {v}" for k, v in counts.items()))
        except APIError as error:
            say(WARN, f"{app.app_id}: could not list reports ({error})")
        try:
            main.get(f"/v1/apps/{app.app_id}/customerReviews?limit=1")
            say(OK, f"{app.app_id}: customer reviews readable")
        except APIError as error:
            say(WARN, f"{app.app_id}: customer reviews not readable ({error})")
    try:
        fetch.ensure_dir(cfg.data_dir)
        say(OK, f"data folder {cfg.data_dir}")
    except OSError as error:
        say(FAIL, f"data folder {cfg.data_dir}: {error}")
        failures += 1
    return 1 if failures else 0


# ---------------------------------------------------------------- fetch / report / chart

def cmd_fetch(cfg, args) -> int:
    parts = set((args.only or "sales,analytics,ranks,reviews").split(","))
    apps = cfg.find_app(args.app)
    fetch.ensure_dir(cfg.data_dir)
    main = client_for(cfg, "default")
    reports_client = client_for(cfg, "reports")
    status = 0
    if "sales" in parts:
        try:
            fetch.fetch_sales(cfg, reports_client, days=args.sales_days)
        except APIError as error:
            print(f"sales: {error}")
            status = 1
    for app in apps:
        print(f"--- {app.label}")
        if "analytics" in parts:
            try:
                fetch.fetch_analytics(cfg, reports_client, app)
            except APIError as error:
                print(f"analytics: {error}")
                status = 1
        if "ranks" in parts:   # keyword ranks (if configured) and rating counts, public iTunes API
            fetch.fetch_ranks(cfg, app)
        if "reviews" in parts:
            try:
                fetch.fetch_app_info(cfg, main, app)
                fetch.fetch_reviews(cfg, main, app)
                fetch.fetch_versions(cfg, main, app)
            except APIError as error:
                print(f"reviews/versions: {error}")
                status = 1
    return status


def cmd_report(cfg, args) -> int:
    for app in cfg.find_app(args.app):
        path, text = report.write(cfg, app)
        if args.stdout:
            print(text)
        print(f"report written: {path}")
    return 0


def cmd_chart(cfg, args) -> int:
    apps = cfg.find_app(args.app)
    if len(apps) != 1:
        print("several apps configured: pass --app")
        return 2
    if args.what == "downloads":
        print(report.to_json(report.chart_downloads(cfg, apps[0], args.days or 60)))
    else:
        print(report.to_json(report.chart_usage(cfg, apps[0], args.days or 30)))
    return 0


# ---------------------------------------------------------------- the other skills of the pack (read-only)

def one_app(cfg, wanted):
    apps = cfg.find_app(wanted)
    if len(apps) != 1:
        raise config.ConfigError("several apps configured: pass --app")
    return apps[0]


def cmd_referrers(cfg, args) -> int:
    app = one_app(cfg, args.app)
    d = report.AppData(cfg, app)
    summary = d.referrers(args.days or 30)
    if summary is None:
        state = fetch.read_json(os.path.join(cfg.app_dir(app.app_id), "state.json"), {}) or {}
        if state.get("analytics_request_id"):
            why = "No Analytics download report on disk yet: run `fetch` (Apple adds a day of reports every day)."
        else:
            why = ("No Analytics download report on disk, and `fetch` has found no ONGOING Analytics Report request "
                   "for this app. Run `setup` to check; `create-request --yes` creates one (a write, with your OK), "
                   "and Apple's first reports follow a day or two later.")
        print(report.to_json({"error": why}) if args.json else why)
        return 1
    cache_path = os.path.join(cfg.data_dir, "_lookup", "bundles.json")
    missing = referrers.unresolved_bundles(summary, d.bundle_names)
    if missing:
        names = referrers.resolve_names(missing, dict(d.bundle_names), fetch.itunes)
        fetch.write_json(cache_path, names)
        d.bundle_names = names
        summary = d.referrers(args.days or 30)
    if args.json:
        print(report.to_json(summary))
    else:
        print("\n".join(referrers.render(summary, absolute=not args.percent_only)))
    return 0


def _sound(audio) -> str:
    """What to say about a saved video's sound: with the music, or silent when the browser has no AAC encoder."""
    return {"aac": " + AAC music", "none": ", silent: this browser cannot encode AAC"}.get(audio, "")


def cmd_wrapped(cfg, args) -> int:
    app = one_app(cfg, args.app)
    period = args.period or ("week" if args.week else "month" if args.month else "year" if args.year else "days")
    try:
        paths = wrapped.write(cfg, app, days=args.days or 30, absolute=args.absolute and not args.percent_only,
                              lang=args.lang, out_dir=args.out, png=not args.no_png, period=period, week=args.week,
                              month=args.month, year=args.year, with_story=args.story, video=not args.no_video,
                              accent=args.accent, icon=args.icon)
    except fetch.DataError:
        raise
    except ValueError as error:   # a malformed --week / --month
        print(f"wrapped: {error}")
        return 2
    card = paths.pop("card")
    if card.get("error"):
        print(f"No card: {card['error']}.")
        return 1
    if not card.get("end"):
        print("No download data on disk yet: run `fetch` first.")
        return 1
    print(f"card:  {paths['html']} (animated; open it to play, or to save the PNG and the MP4)")
    print(f"svg:   {paths['svg']} (static)")
    if paths["png"]:
        print(f"png:   {paths['png']} (1080x1350, {paths['png_method']})")
    elif args.no_png:
        print("png:   not rendered (--no-png)")
    else:
        print("png:   not rendered (no Chrome, Chromium, Edge or Brave found, and no Quick Look): open the HTML page "
              "and press \"Save image (PNG)\" at the end.")
    if paths["mp4"]:
        print(f"video: {paths['mp4']} (1080x1350, H.264{_sound(paths.get('mp4_audio'))})")
    if paths["story"]:
        story = paths["story"]
        print(f"story: {story['html']} ({story['scenes']} scenes, 1080x1920)")
        for png in story["pngs"]:
            print(f"  {png}")
        if story["mp4"]:
            print(f"  {story['mp4']} (video, H.264{_sound(story.get('mp4_audio'))})")
    if paths["export_error"]:
        print(f"(the browser could not save every file: {paths['export_error']}; the HTML pages can)")
    shown = {"period": {"kind": card.get("kind"), "start": card.get("start"), "end": card.get("end"),
                        "clock": card.get("clock"), "partial": card.get("partial"),
                        "since_launch": card.get("since_launch"), "data_since": card.get("since")},
             "headline": card.get("headline"), "tiles": card.get("all_tiles"),
             "sources": [{"label": s["label"], "share": round(s["share"], 3)} for s in card.get("sources", [])],
             "sources_window": card.get("sources_window"), "return_window": card.get("return_window"),
             "notes": card.get("notes")}
    if args.open:   # the story if there is one: the person taps through it, then saves the video from the page
        page = paths["story"]["html"] if paths["story"] else paths["html"]
        opened = webbrowser.open(Path(page).resolve().as_uri())
        print(f"opened: {page}" if opened else f"open this page in a browser: {page}")
    print(report.to_json(shown))
    return 0


def cmd_reviews(cfg, args) -> int:
    if args.store:
        countries = [c.strip().lower() for c in (args.country or "us").split(",") if c.strip()]
        items = []
        for country in countries:
            items += reviews.public_reviews(args.store, country, lambda url: fetch.read_url_json(url), args.pages)
        folder = fetch.ensure_dir(os.path.join(cfg.data_dir, "_public", "reviews"))
        fetch.write_json(os.path.join(folder, f"{args.store}-{'-'.join(countries)}.json"), items)
        title = f"Public reviews of app {args.store} ({', '.join(c.upper() for c in countries)})"
        lines = reviews.render(title, items, args.max_rating, args.show)
    else:
        app = one_app(cfg, args.app)
        items = None
        try:
            items = fetch.fetch_reviews(cfg, client_for(cfg, "default"), app, log=lambda _: None)
        except (APIError, SigningError, config.ConfigError) as error:
            print(f"(could not refresh reviews from App Store Connect: {error}; using the last fetched copy)")
        if items is None:
            items = fetch.read_json(os.path.join(cfg.app_dir(app.app_id), "reviews.json"))
            items = [r for r in items if isinstance(r, dict)] if isinstance(items, list) else None
        if items is None:
            print("No reviews on disk: run `fetch --only reviews` first.")
            return 1
        lines = reviews.render(f"Reviews of {app.label} (App Store Connect)", items, args.max_rating, args.show, own=True)
    if args.json:
        print(report.to_json(items))
    else:
        print("\n".join(lines))
    return 0


def cmd_keywords(cfg, args) -> int:
    if args.action == "lint":
        app = one_app(cfg, args.app)
        data = kw.fetch_localizations(client_for(cfg, "default"), app.app_id)
        fetch.write_json(os.path.join(fetch.ensure_dir(cfg.app_dir(app.app_id)), "localizations.json"), data)
        results = [kw.lint_locale(loc, v["name"], v["subtitle"], v["keywords"]) for loc, v in sorted(data["locales"].items())]
        if data["versions"]:
            v = data["versions"][0]
            print(f"Metadata of version {v['version']} ({v['state']}).\n")
        print(report.to_json(results) if args.json else "\n".join(kw.render_lint(results)))
        return 0
    terms = [t for t in args.terms if t.strip()]
    if not terms:
        print("give one or more terms: keywords check \"photo cleaner\" \"swipe photos\" --country us,fr")
        return 2
    app_id = None
    if cfg.apps:
        try:
            app_id = one_app(cfg, args.app).app_id
        except config.ConfigError:
            app_id = None
    rows = []
    for country in [c.strip().lower() for c in (args.country or "us").split(",") if c.strip()]:
        for term in terms:
            try:
                rows.append(kw.check_term(term, country, app_id, fetch.itunes))
            except Exception as error:   # network, quota
                rows.append({"term": term, "country": country, "error": type(error).__name__})
            time.sleep(cfg.itunes_delay)
    print(report.to_json(rows) if args.json else "\n".join(kw.render_check(rows)))
    return 0


def cmd_release_notes(cfg, args) -> int:
    if args.check:
        results = notes.check(notes.load_notes(args.check), args.limit)
        bad = 0
        for r in results:
            status = "ok" if not r["findings"] else "; ".join(r["findings"])
            bad += bool(r["findings"])
            print(f"{r['locale']:8} {r['characters']:5} chars  {status}")
        return 1 if bad else 0
    try:
        log = notes.commits_since(args.repo, args.since)
    except (RuntimeError, OSError) as error:
        print(f"git: {error}")
        log = {"repo": args.repo, "since": args.since or "?", "commits": []}
    metadata = None
    if cfg.apps and cfg.issuer_id and cfg.key_id:
        try:
            metadata = kw.fetch_localizations(client_for(cfg, "default"), one_app(cfg, args.app).app_id)
        except (APIError, SigningError, config.ConfigError) as error:
            print(f"(App Store metadata not read: {error})")
    print("\n".join(notes.render_context(log, metadata)))
    return 0


def cmd_launch(cfg, args) -> int:
    if args.action == "check":
        with open(args.file, encoding="utf-8") as f:
            posts = launch.check_posts(f.read(), args.limit)
        for p in posts:
            print(f"post {p['post']}: {p['length']}/{p['limit']} {'ok' if p['ok'] else 'TOO LONG'}")
        return 0 if all(p["ok"] for p in posts) else 1
    app_id, country, app = args.store, args.country or "us", None
    if not app_id:
        app = one_app(cfg, args.app)
        app_id = app.app_id
    info = launch.facts(app_id, country, fetch.itunes)
    if not info:
        print(f"app {app_id} not found in the {country.upper()} storefront")
        return 1
    if not args.absolute:
        info.pop("rating_count", None)
    out = {"store": info}
    if app is not None:
        out["audit_percentages"] = launch.audit_percentages(cfg, app)
    print(report.to_json(out))
    return 0


# ---------------------------------------------------------------- writes

def cmd_create_request(cfg, args) -> int:
    app = cfg.find_app(args.app)[0]
    reports_client = client_for(cfg, "reports")
    existing = fetch.find_request(cfg, reports_client, app)
    if existing:
        print(f"an ONGOING request already exists for {app.label}: nothing to create")
        return 0
    if not args.yes:
        print(f"Would create an ONGOING Analytics Report request for {app.label} (a write in App Store Connect). "
              "Re-run with --yes once the user has agreed.")
        return 3
    request_id = fetch.create_request(reports_client, app.app_id)
    fetch.write_json(os.path.join(fetch.ensure_dir(cfg.app_dir(app.app_id)), "state.json"),
                     {"analytics_request_id": request_id})
    print(f"created ({config.mask(request_id, 4)}). Apple produces the first daily files 1-2 days from now; "
          "run `fetch` then.")
    return 0


def cmd_reply(cfg, args) -> int:
    app = cfg.find_app(args.app)[0]
    with open(args.text_file, encoding="utf-8") as f:
        text = f.read().strip()
    if not text:
        print("empty reply text")
        return 2
    if not args.yes:
        print(f"Would post this public reply to review {args.review_id} of {app.label}:\n---\n{text}\n---\n"
              "Re-run with --yes once the user has approved this exact text.")
        return 3
    response_id = fetch.post_reply(client_for(cfg, "default"), args.review_id, text)
    print(f"reply posted (response {config.mask(response_id, 4)}); Apple shows it after moderation")
    return 0


def cmd_init(cfg_path, args) -> int:
    path = config.write_template(cfg_path)
    print(f"template written to {path} (permissions 600). Fill in issuer_id, key_id, vendor_number and apps; "
          "the .p8 key itself stays where it is (key_path points to it).")
    return 0


# ---------------------------------------------------------------- entry point

def positive(value: str) -> int:
    """--days: a whole number of days, 1 or more."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number: {value!r}") from None
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", help="config file (default ~/.config/app-store-audit/config.json, "
                                         "or APP_STORE_AUDIT_CONFIG)")
    p = argparse.ArgumentParser(prog="audit.py", description="Local, read-only App Store Connect audit.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", required=True)
    _add = sub.add_parser

    def add_parser(name, **kwargs):
        return _add(name, parents=[common], **kwargs)

    sub.add_parser = add_parser
    sub.add_parser("init", help="write a config template (no secrets)")
    s = sub.add_parser("setup", help="check keys, roles, vendor number and the ONGOING Analytics request")
    s.add_argument("--app")
    s = sub.add_parser("fetch", help="download sales, analytics reports, ranks, reviews into the data folder")
    s.add_argument("--app")
    s.add_argument("--only", help="comma list among sales,analytics,ranks,reviews")
    s.add_argument("--sales-days", type=int, help="days of sales history for this run (1-365, default: config)")
    s = sub.add_parser("report", help="write the markdown report")
    s.add_argument("--app")
    s.add_argument("--stdout", action="store_true", help="also print the report")
    s = sub.add_parser("chart", help="print chart data as JSON")
    s.add_argument("what", choices=["downloads", "usage"])
    s.add_argument("--app")
    s.add_argument("--days", type=positive)
    s = sub.add_parser("referrers", help="which apps and websites (AI assistants included) send you users")
    s.add_argument("--app")
    s.add_argument("--days", type=positive)
    s.add_argument("--json", action="store_true")
    s.add_argument("--percent-only", action="store_true", help="shares only, no counts")
    s = sub.add_parser("wrapped", help="shareable card (1080x1350) and story (1080x1920) for a week, a month, a year "
                                       "or since launch; percentages only by default")
    s.add_argument("--app")
    s.add_argument("--period", choices=wrapped.PERIODS, help="days (default, with --days), week, month, year, all")
    s.add_argument("--days", type=positive, help="for --period days (default 30)")
    s.add_argument("--week", help="ISO week, e.g. 2026-W48 (default: the last complete week)")
    s.add_argument("--month", help="e.g. 2026-11 (default: the last complete month)")
    s.add_argument("--year", type=int, help="e.g. 2026 (default: this year so far)")
    s.add_argument("--story", action="store_true", help="also write the story (1080x1920, up to 10 scenes, about 50 s, with music): a page to tap through, and its MP4")
    s.add_argument("--lang", choices=sorted(wrapped.TEXT), default="en")
    s.add_argument("--absolute", action="store_true", help="also show counts")
    s.add_argument("--percent-only", action="store_true", help="percentages, indices and shares only (the default)")
    s.add_argument("--out", help="output folder (default: <data>/<app>/wrapped)")
    s.add_argument("--no-png", action="store_true", help="write the pages only (no browser)")
    s.add_argument("--no-video", action="store_true", help="skip the MP4 files")
    s.add_argument("--accent", help="accent colour as #RRGGBB (default #FF4B1F)")
    s.add_argument("--icon", help="PNG or JPEG to show as the app icon (default: the App Store icon saved by fetch)")
    s.add_argument("--open", action="store_true", help="open the story (else the card) in the default browser")
    s = sub.add_parser("reviews", help="your reviews (reply status) or any app's public reviews, with complaint signals")
    s.add_argument("--app")
    s.add_argument("--store", help="public reviews of any app id (a competitor, or yours with versions)")
    s.add_argument("--country", help="storefronts for --store, comma separated (default us)")
    s.add_argument("--pages", type=int, default=10, help="pages of 50 per storefront for --store (max 10)")
    s.add_argument("--max-rating", type=int, default=3)
    s.add_argument("--show", type=int, default=40)
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("keywords", help="check terms in public search, or lint your keyword field per locale")
    s.add_argument("action", choices=["check", "lint"])
    s.add_argument("terms", nargs="*")
    s.add_argument("--app")
    s.add_argument("--country", help="storefronts, comma separated (default us)")
    s.add_argument("--json", action="store_true")
    s = sub.add_parser("release-notes", help="git changes and current What's New per locale, or check drafted notes")
    s.add_argument("--repo", default=".")
    s.add_argument("--since", help="tag, commit or YYYY-MM-DD (default: newest tag)")
    s.add_argument("--app")
    s.add_argument("--check", metavar="FILE", help="JSON {locale: text} or a file with '## <locale>' headings")
    s.add_argument("--limit", type=int, default=notes.WHATS_NEW_LIMIT)
    s = sub.add_parser("launch", help="facts for a launch post, or check post lengths the way X counts them")
    s.add_argument("action", choices=["facts", "check"])
    s.add_argument("file", nargs="?", help="for check: posts separated by lines with only ---")
    s.add_argument("--app")
    s.add_argument("--store", help="any app id (default: the configured app)")
    s.add_argument("--country")
    s.add_argument("--absolute", action="store_true", help="include the public rating count")
    s.add_argument("--limit", type=int, default=launch.X_LIMIT)
    s = sub.add_parser("create-request", help="WRITE: create the ONGOING Analytics Report request (needs --yes)")
    s.add_argument("--app", required=True)
    s.add_argument("--yes", action="store_true")
    s = sub.add_parser("reply", help="WRITE: post a public reply to a review (needs --yes)")
    s.add_argument("--app", required=True)
    s.add_argument("--review-id", required=True)
    s.add_argument("--text-file", required=True)
    s.add_argument("--yes", action="store_true")
    return p


def main(argv: List[str] = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "init":
            return cmd_init(args.config, args)
        if args.command == "launch" and args.action == "check":
            return cmd_launch(None, args)
        cfg = config.load(args.config)
        handler = {"setup": cmd_setup, "fetch": cmd_fetch, "report": cmd_report, "chart": cmd_chart,
                   "referrers": cmd_referrers, "wrapped": cmd_wrapped, "reviews": cmd_reviews,
                   "keywords": cmd_keywords, "release-notes": cmd_release_notes, "launch": cmd_launch,
                   "create-request": cmd_create_request, "reply": cmd_reply}[args.command]
        return handler(cfg, args)
    except config.ConfigError as error:
        print(f"config: {error}")
        return 2
    except SigningError as error:
        print(f"signing: {error}")
        return 2
    except APIError as error:
        print(f"App Store Connect: {error}")
        return 1
    except fetch.DataError as error:
        print(f"data: {error}")
        return 1
