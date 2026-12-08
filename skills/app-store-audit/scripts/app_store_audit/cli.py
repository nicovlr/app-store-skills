"""Command line: init, setup, fetch, report, chart (read-only) and create-request, reply (writes, need --yes)."""
from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import sys
from typing import List

from . import __version__, analysis, config, fetch, report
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
            fetch.fetch_sales(cfg, reports_client)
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
    s = sub.add_parser("report", help="write the markdown report")
    s.add_argument("--app")
    s.add_argument("--stdout", action="store_true", help="also print the report")
    s = sub.add_parser("chart", help="print chart data as JSON")
    s.add_argument("what", choices=["downloads", "usage"])
    s.add_argument("--app")
    s.add_argument("--days", type=int)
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
        cfg = config.load(args.config)
        handler = {"setup": cmd_setup, "fetch": cmd_fetch, "report": cmd_report, "chart": cmd_chart,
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
