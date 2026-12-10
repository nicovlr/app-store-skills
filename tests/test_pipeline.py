import base64
import datetime
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

from tests import FIXTURES, SCRIPTS
from app_store_audit import client, config, fetch, report
from app_store_audit.cli import main

APP = "1234567890"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 24     # enough of a PNG for the type check


def make_config(data_dir, **extra):
    raw = {"issuer_id": "00000000-0000-0000-0000-000000000000", "key_id": "TESTKEY123", "vendor_number": "80000001",
           "data_dir": data_dir, "apps": [{"app_id": APP, "name": "Demo App", "keywords": {"us": ["demo"]}}]}
    raw.update(extra)
    path = os.path.join(data_dir, "config.json")
    with open(path, "w") as f:
        json.dump(raw, f)
    return path


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg_path = make_config(self.tmp)
        self.cfg = config.load(self.cfg_path, env={})
        shutil.copytree(os.path.join(FIXTURES, "sales"), self.cfg.sales_dir())
        shutil.copytree(os.path.join(FIXTURES, "analytics"), os.path.join(self.cfg.app_dir(APP), "analytics"))
        os.makedirs(os.path.join(self.cfg.app_dir(APP), "ranks"))
        for when, pos, ratings in (("2026-01-10", 40, [3, 4.67]), ("2026-01-21", 12, [5, 4.8])):
            with open(os.path.join(self.cfg.app_dir(APP), "ranks", when + ".json"), "w") as f:
                json.dump({"date": when, "keywords": {"us:demo": pos, "us:other": None}, "ratings": {"us": ratings}}, f)
        with open(os.path.join(self.cfg.app_dir(APP), "reviews.json"), "w") as f:
            json.dump([{"id": "r1", "date": "2026-01-15", "territory": "USA", "rating": 2, "title": "Crashes",
                        "body": "It closes when I open it.", "answered": False},
                       {"id": "r2", "date": "2026-01-14", "territory": "FRA", "rating": 5, "title": "Top",
                        "body": "Super.", "answered": True}], f)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_full_report(self):
        text = report.build(self.cfg, self.cfg.apps[0], today="2026-01-21")
        for expected in ["# App Store audit: Demo App (1234567890)",
                         "## Downloads (Sales reports, Pacific-time days)",
                         "Data up to **2026-01-07** (Pacific)",
                         "## Where users come from (Analytics Reports, UTC days)",
                         "| App Store search (searched the App Store) | 12 |",
                         "25 % (5/20)", "too few (1/5)",
                         "## Retention (first-time installs, devices that share analytics)",
                         "| Next day | 6 | 25 | 24 % |",
                         "2026-01-19, 2026-01-20 excluded",
                         "no crash report file received",
                         "| US | demo | 12 | 40 | +28 |",
                         "US 5 (4.8★, +2 since 2026-01-10)",
                         "1 without a reply", "`r1`"]:
            self.assertIn(expected, text)
        self.assertNotIn("9876543210", text)       # another app of the account never leaks into the report

    def test_report_without_any_data(self):
        empty = config.load(make_config(tempfile.mkdtemp()), env={})
        text = report.build(empty, empty.apps[0], today="2026-01-21")
        self.assertIn("No download data on disk yet", text)
        self.assertIn("## Data notes", text)

    def test_charts(self):
        dl = report.chart_downloads(self.cfg, self.cfg.apps[0], days=3)
        self.assertEqual(dl["days"], "UTC")
        self.assertEqual([r["date"] for r in dl["rows"]], ["2026-01-09", "2026-01-10", "2026-01-11"])
        self.assertEqual(dl["rows"][1]["App Store search"], 3)
        usage = report.chart_usage(self.cfg, self.cfg.apps[0])
        flags = {r["date"]: r["provisional"] for r in usage["rows"]}
        self.assertTrue(flags["2026-01-20"])
        self.assertFalse(flags["2026-01-12"])

    def test_cli_report_and_chart(self):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["report", "--config", self.cfg_path]), 0)
            self.assertEqual(main(["chart", "usage", "--config", self.cfg_path, "--days", "5"]), 0)
        self.assertIn("report written:", out.getvalue())
        chart = json.loads(out.getvalue().strip().splitlines()[-1])
        self.assertEqual(len(chart["rows"]), 5)


class ConfigTest(unittest.TestCase):
    def test_environment_overrides_and_key_fallback(self):
        tmp = tempfile.mkdtemp()
        cfg = config.load(make_config(tmp), env={"ASC_VENDOR_NUMBER": "80000002", "ASC_APP_ID": "1111111111"})
        self.assertEqual(cfg.vendor_number, "80000002")
        self.assertEqual([a.app_id for a in cfg.apps], [APP, "1111111111"])
        self.assertEqual(cfg.key("reports")[0], "TESTKEY123")      # no reports key: the default one is used
        self.assertTrue(cfg.key()[1].endswith("AuthKey_TESTKEY123.p8"))
        cfg2 = config.load(make_config(tmp, reports_key_id="REPORTS99"), env={})
        self.assertEqual(cfg2.key("reports")[0], "REPORTS99")
        with self.assertRaises(config.ConfigError):
            cfg.find_app("nope")
        self.assertEqual(cfg.find_app("demo app")[0].app_id, APP)
        shutil.rmtree(tmp)

    def test_template_is_private_and_never_overwritten(self):
        tmp = tempfile.mkdtemp()
        path = config.write_template(os.path.join(tmp, "sub", "config.json"))
        self.assertFalse(config.loose_permissions(path))
        with self.assertRaises(config.ConfigError):
            config.write_template(path)
        shutil.rmtree(tmp)

    def test_mask(self):
        self.assertEqual(config.mask("80000001"), "…001")
        self.assertEqual(config.mask(None), "(not set)")


@unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
class SigningTest(unittest.TestCase):
    def test_jwt_signature_verifies(self):
        tmp = tempfile.mkdtemp()
        key, pub = os.path.join(tmp, "AuthKey_TEST.p8"), os.path.join(tmp, "pub.pem")
        ec = subprocess.run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout"], capture_output=True, check=True)
        subprocess.run(["openssl", "pkcs8", "-topk8", "-nocrypt", "-out", key], input=ec.stdout, check=True, capture_output=True)
        subprocess.run(["openssl", "ec", "-in", key, "-pubout", "-out", pub], check=True, capture_output=True)
        token = client.make_jwt("issuer", "KEYID", key, now=1_700_000_000)
        header, payload, signature = token.split(".")
        pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
        self.assertEqual(json.loads(base64.urlsafe_b64decode(pad(header))), {"alg": "ES256", "kid": "KEYID", "typ": "JWT"})
        claims = json.loads(base64.urlsafe_b64decode(pad(payload)))
        self.assertEqual(claims["aud"], "appstoreconnect-v1")
        self.assertLessEqual(claims["exp"] - claims["iat"], 1200)
        raw = base64.urlsafe_b64decode(pad(signature))
        self.assertEqual(len(raw), 64)

        def der_int(b):
            b = b.lstrip(b"\0") or b"\0"
            if b[0] & 0x80:
                b = b"\0" + b
            return b"\x02" + bytes([len(b)]) + b
        body = der_int(raw[:32]) + der_int(raw[32:])
        sig_path = os.path.join(tmp, "sig.der")
        with open(sig_path, "wb") as f:
            f.write(b"\x30" + bytes([len(body)]) + body)
        check = subprocess.run(["openssl", "dgst", "-sha256", "-verify", pub, "-signature", sig_path],
                               input=f"{header}.{payload}".encode(), capture_output=True)
        self.assertEqual(check.returncode, 0, check.stdout + check.stderr)
        shutil.rmtree(tmp)

    def test_bad_key_file(self):
        with self.assertRaises(client.SigningError):
            client.make_jwt("issuer", "KEYID", "/nonexistent/AuthKey_X.p8")


class SafetyTest(unittest.TestCase):
    def test_writes_refused_without_explicit_flag(self):
        c = client.Client("issuer", "KEYID", "/nonexistent.p8")
        with self.assertRaises(PermissionError):
            c.request("/v1/analyticsReportRequests", method="POST", body={})
        with self.assertRaises(PermissionError):
            c.request("/v1/customerReviewResponses", method="POST", body={})

    def test_write_bodies(self):
        body = fetch.create_request_body(APP)
        self.assertEqual(body["data"]["attributes"]["accessType"], "ONGOING")
        self.assertEqual(body["data"]["relationships"]["app"]["data"]["id"], APP)
        reply = fetch.reply_body("r1", "Thanks!")
        self.assertEqual(reply["data"]["relationships"]["review"]["data"], {"type": "customerReviews", "id": "r1"})

    def test_pick_ongoing_skips_stopped_and_snapshots(self):
        reqs = [{"id": "a", "accessType": "ONE_TIME_SNAPSHOT", "stoppedDueToInactivity": False},
                {"id": "b", "accessType": "ONGOING", "stoppedDueToInactivity": True},
                {"id": "c", "accessType": "ONGOING", "stoppedDueToInactivity": False}]
        self.assertEqual(fetch.pick_ongoing(reqs)["id"], "c")
        self.assertIsNone(fetch.pick_ongoing(reqs[:2]))


class FetchHelpersTest(unittest.TestCase):
    def test_merge_segments_keeps_one_header(self):
        merged = fetch.merge_segments(["﻿Date\tCounts\n2026-01-01\t1\n", "Date\tCounts\n2026-01-02\t2\n"])
        self.assertEqual(merged.decode(), "Date\tCounts\n2026-01-01\t1\n2026-01-02\t2\n")

    def test_ranks_snapshot(self):
        tmp = tempfile.mkdtemp()
        cfg = config.load(make_config(tmp, itunes_delay=0), env={})

        def fake(path, params):
            if path == "search":
                return {"results": [{"trackId": 1}, {"trackId": 2}, {"trackId": int(APP)}]}
            if params["country"] == "us":
                return {"results": [{"userRatingCount": 7, "averageUserRating": 4.71, "releaseDate": "2025-06-02T07:00:00Z"}]}
            return {"results": [{"releaseDate": "2025-10-04T07:00:00Z"}]}    # reached other storefronts later

        out = fetch.fetch_ranks(cfg, cfg.apps[0], log=lambda s: None, today="2026-01-21", sleep=lambda s: None, get=fake)
        self.assertEqual(out["keywords"], {"us:demo": 3})
        self.assertEqual(out["ratings"], {"us": [7, 4.71]})
        self.assertEqual(out["released"], "2025-06-02")
        self.assertNotIn("artwork", out)                     # no icon in the lookup: nothing saved, no key
        self.assertEqual(report.AppData(cfg, cfg.apps[0]).released, "2025-06-02")
        self.assertIsNone(report.AppData(cfg, cfg.apps[0]).icon)
        self.assertTrue(os.path.exists(os.path.join(cfg.app_dir(APP), "ranks", "2026-01-21.json")))
        shutil.rmtree(tmp)

    def test_icon(self):
        tmp = tempfile.mkdtemp()
        cfg = config.load(make_config(tmp, itunes_delay=0), env={})
        art = "https://is1-ssl.mzstatic.com/image/thumb/Purple/v4/ab/AppIcon/512x512bb.jpg"
        self.assertEqual(fetch.icon_url(art), art.replace("512x512bb.jpg", "1024x1024bb.png"))
        self.assertEqual(fetch.image_kind(PNG), "png")
        self.assertEqual(fetch.image_kind(b"\xff\xd8\xff\xe0rest"), "jpg")
        self.assertIsNone(fetch.image_kind(b"<html>"))
        with self.assertRaises(ValueError):
            fetch.read_url_bytes("https://example.com/icon.png")
        asked = []

        def lookup(path, params):
            return {"results": [{"artworkUrl512": art}]} if path == "lookup" else {"results": []}

        def image(url):
            asked.append(url)
            return PNG

        out = fetch.fetch_ranks(cfg, cfg.apps[0], log=lambda s: None, today="2026-01-21", sleep=lambda s: None,
                                get=lookup, get_bytes=image)
        self.assertEqual(out["artwork"], art)
        self.assertEqual(asked, [fetch.icon_url(art)])         # the 1024 px PNG first
        icon = os.path.join(cfg.app_dir(APP), "icon.png")
        self.assertEqual(report.AppData(cfg, cfg.apps[0]).icon, icon)
        self.assertEqual(oct(os.stat(icon).st_mode & 0o777), "0o600")

        def png_refused(url):                                  # 1024 px refused: the 512 px JPEG replaces the PNG
            if url.endswith(".png"):
                raise OSError("404")
            return b"\xff\xd8\xff\xe0jpeg"

        self.assertTrue(fetch.fetch_icon(cfg, cfg.apps[0], art, png_refused).endswith("icon.jpg"))
        self.assertFalse(os.path.exists(icon))
        self.assertIsNone(fetch.fetch_icon(cfg, cfg.apps[0], art, lambda url: b"<html>"))
        shutil.rmtree(tmp)


    def test_screenshots(self):
        """The first App Store screenshots come with the icon, from the same public lookup: three at most, saved
        next to the icon; one that cannot be read is skipped, and older ones are removed."""
        tmp = tempfile.mkdtemp()
        cfg = config.load(make_config(tmp, itunes_delay=0), env={})
        art = "https://is1-ssl.mzstatic.com/image/thumb/Purple/v4/ab/AppIcon/512x512bb.jpg"
        shots = [f"https://is1-ssl.mzstatic.com/image/thumb/Purple/v4/ab/shot{i}/392x696bb.jpg" for i in range(5)]
        asked = []

        def lookup(path, params):
            return {"results": [{"artworkUrl512": art, "screenshotUrls": shots}]} if path == "lookup" else {}

        def image(url):
            asked.append(url)
            if "shot1" in url:
                raise OSError("404")
            return b"\xff\xd8\xff\xe0jpeg" if "shot" in url else PNG

        folder = cfg.app_dir(APP)
        os.makedirs(folder, exist_ok=True)
        for name in ("shot-3.jpg", "shot-12.png", "shot-notes.txt"):
            with open(os.path.join(folder, name), "wb") as f:
                f.write(b"old")
        fetch.fetch_ranks(cfg, cfg.apps[0], log=lambda s: None, today="2026-01-21", sleep=lambda s: None,
                          get=lookup, get_bytes=image)
        big = [u.replace("392x696bb", "900x2700bb") for u in shots]
        # the first three only, 900 px wide; the thumbnail when the large one cannot be read
        self.assertEqual([u for u in asked if "shot" in u], [big[0], big[1], shots[1], big[2]])
        data = report.AppData(cfg, cfg.apps[0])
        self.assertEqual([os.path.basename(p) for p in data.shots], ["shot-1.jpg", "shot-2.jpg"])
        self.assertTrue(os.path.exists(os.path.join(folder, "shot-notes.txt")))   # not one of ours: left alone
        self.assertEqual(oct(os.stat(data.shots[0]).st_mode & 0o777), "0o600")
        self.assertEqual(fetch.fetch_screenshots(cfg, cfg.apps[0], ["https://example.com/a.jpg"]), [])
        # "bb" fits the image in the box: three times as tall as wide, the width is the limit (900 px)
        self.assertEqual(fetch.shot_url("https://a.mzstatic.com/x/shot.png/392x696bb.jpg"),
                         "https://a.mzstatic.com/x/shot.png/900x2700bb.jpg")
        self.assertEqual(fetch.shot_url("https://a.mzstatic.com/x/s.png/300x0w.jpg"), "https://a.mzstatic.com/x/s.png/900x2700bb.jpg")
        big = "https://a.mzstatic.com/x/s.png/1290x2796bb.png"
        self.assertEqual(fetch.shot_url(big), big)                       # already large enough
        self.assertEqual(fetch.shot_url("https://example.com/a.jpg"), "https://example.com/a.jpg")
        self.assertEqual(report.AppData(cfg, cfg.apps[0]).shots, [])       # the wrong host: nothing kept
        with open(os.path.join(folder, "shot-10.jpg"), "wb") as f, open(os.path.join(folder, "shot-2.jpg"), "wb") as g:
            f.write(b"x"), g.write(b"x")
        self.assertEqual([os.path.basename(p) for p in report.AppData(cfg, cfg.apps[0]).shots],
                         ["shot-2.jpg", "shot-10.jpg"])                     # in number order
        shutil.rmtree(tmp)


class OpenWrappedTest(unittest.TestCase):
    def test_open_shows_the_story_in_the_browser(self):
        from unittest import mock
        tmp = tempfile.mkdtemp()
        path = make_config(tmp, min_sample=1)       # the fixtures hold a handful of downloads
        cfg = config.load(path, env={})
        shutil.copytree(os.path.join(FIXTURES, "sales"), cfg.sales_dir())
        shutil.copytree(os.path.join(FIXTURES, "analytics"), os.path.join(cfg.app_dir(APP), "analytics"))
        folder = os.path.join(tmp, "w")
        out = io.StringIO()
        with mock.patch("webbrowser.open", return_value=True) as opened, redirect_stdout(out):
            self.assertEqual(main(["wrapped", "--config", path, "--no-png", "--year", "2026", "--story", "--open",
                                   "--out", folder]), 0)
            self.assertEqual(main(["wrapped", "--config", path, "--no-png", "--year", "2026", "--out", folder]), 0)
        self.assertEqual(opened.call_count, 1)                    # only with --open
        url = opened.call_args[0][0]
        self.assertTrue(url.startswith("file://") and url.endswith("wrapped-2026-story.html"), url)
        self.assertIn("opened: ", out.getvalue())
        shutil.rmtree(tmp)


class SalesHistoryTest(unittest.TestCase):
    def test_days_override_and_no_sale_days(self):
        tmp = tempfile.mkdtemp()
        cfg = config.load(make_config(tmp, sales_days=3), env={})

        class NoSales:
            asked = []

            def get(self, path, **kw):
                self.asked.append(path)
                raise client.APIError(404, "There were no sales for the date specified.")

        now = datetime.datetime(2026, 1, 21, 18, 0, tzinfo=datetime.timezone.utc)
        fake = NoSales()
        fetch.fetch_sales(cfg, fake, log=lambda s: None, now=now)
        self.assertEqual(len(fake.asked), 3)
        fetch.fetch_sales(cfg, fake, log=lambda s: None, now=now, days=10)   # only the 7 older days are asked
        self.assertEqual(len(fake.asked), 10)
        self.assertEqual(len([n for n in os.listdir(cfg.sales_dir()) if n.endswith(".none")]), 10)
        fetch.fetch_sales(cfg, fake, log=lambda s: None, now=now, days=999)    # Apple keeps 365 days
        self.assertEqual(len(fake.asked), 365)
        shutil.rmtree(tmp)


class EntryPointTest(unittest.TestCase):
    def test_runs_in_isolated_mode(self):
        result = subprocess.run([sys.executable, "-I", os.path.join(SCRIPTS, "audit.py"), "--version"],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stdout.strip(), r"^\d+\.\d+\.\d+$")



class PermissionsTest(unittest.TestCase):
    def test_created_folders_are_owner_only(self):
        tmp = tempfile.mkdtemp()
        deep = os.path.join(tmp, "a", "b", "c")
        fetch.ensure_dir(deep)
        for folder in (os.path.join(tmp, "a"), os.path.join(tmp, "a", "b"), deep):
            self.assertEqual(os.stat(folder).st_mode & 0o077, 0, folder)
        fetch.write_json(os.path.join(deep, "x.json"), {"a": 1})
        self.assertFalse(config.loose_permissions(os.path.join(deep, "x.json")))
        shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main()
