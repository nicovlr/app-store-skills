"""Tests for the pack's other skills: referrers, wrapped card, reviews, keywords, release notes, launch posts.
Fixtures are synthetic. No network: every API call goes through a fake."""
import datetime as dt
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from collections import Counter
from contextlib import redirect_stdout

from tests import FIXTURES
from tests.test_pipeline import APP, make_config
from app_store_audit import analysis as A
from app_store_audit import config, keywords, launch, notes, referrers, report, reviews, wrapped
from app_store_audit.cli import main

D = dt.date.fromisoformat


def loaded_config():
    tmp = tempfile.mkdtemp()
    path = make_config(tmp)
    cfg = config.load(path, env={})
    shutil.copytree(os.path.join(FIXTURES, "sales"), cfg.sales_dir())
    shutil.copytree(os.path.join(FIXTURES, "analytics"), os.path.join(cfg.app_dir(APP), "analytics"))
    return tmp, path, cfg


class ReferrersTest(unittest.TestCase):
    def setUp(self):
        self.tmp, self.path, self.cfg = loaded_config()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_assistant_names(self):
        self.assertEqual(referrers.assistant("App referrer", "com.openai.chat"), "ChatGPT")
        self.assertEqual(referrers.assistant("App referrer", "com.anthropic.claude"), "Claude")
        self.assertIsNone(referrers.assistant("App referrer", "com.google.chrome.ios"))
        self.assertEqual(referrers.assistant("Web referrer", "https://www.perplexity.ai/search?q=x"), "Perplexity")
        self.assertEqual(referrers.assistant("Web referrer", "chatgpt.com"), "ChatGPT")
        self.assertIsNone(referrers.assistant("Web referrer", "notchatgpt.com"))
        self.assertIsNone(referrers.assistant("Web referrer", ""))

    def test_summary_from_detailed_reports(self):
        d = report.AppData(self.cfg, self.cfg.apps[0])
        s = d.referrers(30)
        named = {r["source_info"]: r for r in s["named"]}
        # first-time downloads only, this app only (another app's row and a redownload row are ignored)
        self.assertEqual(named["com.openai.chat"]["first_downloads"], 5)
        self.assertEqual(named["com.openai.chat"]["page_views"], 12)       # Page view events only, not taps
        self.assertTrue(named["com.openai.chat"]["ai"])
        self.assertFalse(named["com.example.notes"]["ai"])
        self.assertTrue(named["www.perplexity.ai"]["ai"])
        self.assertEqual(named["www.perplexity.ai"]["name"], "Perplexity")
        self.assertEqual(s["ai_first_downloads_min"], 11)
        self.assertLessEqual(s["named_share_of_type"]["App referrer"], 1.0)
        self.assertEqual(s["top_referrer"], "ChatGPT")
        self.assertFalse(s["all_named_referrers_ai"])
        self.assertAlmostEqual(sum(s["share_by_type"].values()), 1.0)
        text = "\n".join(referrers.render(s, absolute=False))
        self.assertIn("ChatGPT (`com.openai.chat`)", text)
        self.assertNotIn("| 5 |", text)
        self.assertNotIn("yes |  |", text)
        # Named rows in the fixture: ChatGPT 5, notes app 5, Perplexity 6 first-time downloads, so 31 % / 38 %
        self.assertIn("| App referrer | yes | 31 % |", text)
        self.assertIn("| Web referrer | yes | 38 % |", text)
        self.assertNotRegex(text, r"\| [0-9]+ \|")

    def test_resolve_names_uses_cache_and_lookup(self):
        calls = []

        def fake(path, params):
            calls.append(params)
            return {"results": [{"trackName": "Example Notes"}]} if params["country"] == "gb" else {"results": []}

        cache = referrers.resolve_names(["com.example.notes", "com.known"], {"com.known": "Known"}, fake)
        self.assertEqual(cache["com.example.notes"], "Example Notes")
        self.assertEqual([c["country"] for c in calls], ["us", "gb"])   # stops at the first storefront that knows it


class WrappedTest(unittest.TestCase):
    def setUp(self):
        self.tmp, self.path, self.cfg = loaded_config()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_helpers(self):
        self.assertEqual(wrapped.trailing_mean([1, 2, 3, 4], 2), [1, 1.5, 2.5, 3.5])
        self.assertEqual(wrapped.index_to_peak([1, 2, 4]), [25, 50, 100])
        self.assertEqual(wrapped.index_to_peak([0, 0]), [0, 0])
        self.assertEqual(wrapped.fmt_pct(-12.4, signed=True), "−12 %")
        self.assertEqual(wrapped.wrap("one two three four", 10, 40), ["one two", "three", "four"])

    def test_card_has_shares_but_no_counts(self):
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], days=3, curve_days=3)
        self.assertTrue(card["sources"])
        self.assertTrue(all("count" not in s for s in card["sources"]))
        self.assertAlmostEqual(sum(s["share"] for s in card["sources"]), 1.0, places=6)
        self.assertTrue(max(card["curve"]) == 100)
        svg = wrapped.svg(card)
        self.assertTrue(svg.startswith("<svg") and svg.endswith("</svg>"))
        self.assertIn('width="1080" height="1350"', svg)
        self.assertIn(wrapped.REPO, svg)
        texts = re.findall(r">([^<>]+)</t", svg)
        for t in texts:   # every number shown is a percentage, a date, a day count or the repo link
            for n in re.findall(r"\d+", t.replace(wrapped.REPO, "")):
                self.assertTrue("%" in t or re.search(r"(20\d\d|DAYS|day|Jan|=)", t), t)
        full = wrapped.card_data(self.cfg, self.cfg.apps[0], days=3, absolute=True)
        self.assertTrue(all("count" in s for s in full["sources"] if s["key"] != "other"))

    def test_write_without_browser(self):
        out = os.path.join(self.tmp, "card")
        paths = wrapped.write(self.cfg, self.cfg.apps[0], days=3, out_dir=out, png=False, lang="fr", today="2026-01-21")
        self.assertTrue(os.path.exists(paths["html"]) and paths["html"].endswith("2026-01-21-fr.html"))
        with open(paths["html"], encoding="utf-8") as f:
            page = f.read()
        self.assertIn("Save PNG", page)
        self.assertIn("D'où viennent", page)
        self.assertIsNone(paths["png"])

    def test_png_size_reader(self):
        path = os.path.join(self.tmp, "x.png")
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (1080).to_bytes(4, "big") + (1350).to_bytes(4, "big"))
        self.assertEqual(wrapped.png_size(path), (1080, 1350))
        self.assertIsNone(wrapped.png_size(os.path.join(self.tmp, "missing.png")))


class ReviewsTest(unittest.TestCase):
    FEED = {"feed": {"entry": [
        {"im:name": {"label": "Some App"}},     # app metadata entry in older feeds
        {"id": {"label": "1"}, "updated": {"label": "2026-01-10T10:00:00-07:00"}, "im:rating": {"label": "1"},
         "im:version": {"label": "2.0"}, "title": {"label": "Crashes"}, "content": {"label": "It crashes on launch."}},
        {"id": {"label": "2"}, "updated": {"label": "2026-01-09T10:00:00-07:00"}, "im:rating": {"label": "5"},
         "im:version": {"label": "2.0"}, "title": {"label": "Love it"}, "content": {"label": "No ads, no subscription!"}},
        {"id": {"label": "3"}, "updated": {"label": "2026-01-08T10:00:00-07:00"}, "im:rating": {"label": "2"},
         "im:version": {"label": "1.9"}, "title": {"label": "Trop cher"}, "content": {"label": "L'abonnement est trop cher, et il manque le mode sombre."}},
    ]}}

    def test_parse_feed_and_pages(self):
        items = reviews.parse_feed(self.FEED)
        self.assertEqual([i["id"] for i in items], ["1", "2", "3"])
        self.assertEqual(items[0]["version"], "2.0")
        pages = []

        def fake(url):
            pages.append(url)
            return self.FEED     # the same page again: stops instead of looping
        got = reviews.public_reviews("123", "fr", fake, pages=10)
        self.assertEqual(len(got), 3)
        self.assertEqual(len(pages), 2)
        self.assertEqual(got[0]["territory"], "FR")

    def test_themes_ignore_praise(self):
        self.assertEqual(reviews.themes_of("No ads, no subscription!"), [])
        self.assertEqual(reviews.themes_of("Sans pub et gratuit"), [])
        self.assertIn("ads", reviews.themes_of("Way too many ads now"))
        self.assertIn("crashes and bugs", reviews.themes_of("It crashes on launch."))
        found = reviews.themes_of("L'abonnement est trop cher, et il manque le mode sombre.")
        self.assertIn("price, subscription, paywall", found)
        self.assertIn("missing feature, request", found)

    def test_theme_table_and_render(self):
        items = reviews.parse_feed(self.FEED)
        table = reviews.theme_table(items, max_rating=3)
        self.assertEqual({r["theme"] for r in table},
                         {"crashes and bugs", "price, subscription, paywall", "missing feature, request"})
        self.assertTrue(all(r["reviews"] == 1 for r in table))
        text = "\n".join(reviews.render("Public reviews", items))
        self.assertIn("3 written review(s)", text)
        self.assertIn("v2.0", text)


class KeywordsTest(unittest.TestCase):
    def test_stem_and_fold(self):
        self.assertEqual(keywords.stem("photos"), "photo")
        self.assertEqual(keywords.stem("stories"), "story")
        self.assertEqual(keywords.stem("boxes"), "box")
        self.assertEqual(keywords.stem("glass"), "glass")
        self.assertEqual(keywords.words("Löschen & sortieren"), ["loschen", "sortieren"])

    def test_lint_findings(self):
        r = keywords.lint_locale("en-US", "Swiped: Photo Cleaner", "Swipe to sort your camera roll",
                                 "photos, delete,delete,app,cleanup,albums,album,,")
        text = " | ".join(r["findings"])
        self.assertIn("space(s) around commas", text)
        self.assertIn("empty entr", text)
        self.assertIn("already in the name or subtitle (Apple already indexes them): photos", text)
        self.assertIn("repeated inside the field (plurals count as duplicates): album, delete", text)
        self.assertIn("generic words", text)
        self.assertGreater(r["wasted_estimate"], 0)
        clean = keywords.lint_locale("en-US", "Swiped", "Swipe photos", "delete,cleanup,storage")
        self.assertEqual(clean["findings"], [])
        self.assertEqual(clean["free"], 100 - len("delete,cleanup,storage"))
        over = keywords.lint_locale("fr-FR", "A" * 31, "", "x" * 101)
        self.assertTrue(any("over Apple's limit" in f for f in over["findings"]))
        self.assertTrue(any("name is 31" in f for f in over["findings"]))

    def test_check_term(self):
        def fake(path, params):
            return {"results": [{"trackId": 1, "trackName": "Photo Cleaner Pro", "userRatingCount": 1000},
                                {"trackId": int(APP), "trackName": "Demo", "userRatingCount": 10},
                                {"trackId": 3, "trackName": "Cleaner for Photos", "userRatingCount": 50}]}
        row = keywords.check_term("photo cleaner", "us", APP, fake)
        self.assertEqual(row["rank"], 2)
        self.assertEqual(row["results"], 3)
        self.assertEqual(row["top10_with_term_in_name"], 2)     # word order and plurals do not matter
        self.assertEqual(row["top10_median_ratings"], 50)
        self.assertIn("| US | photo cleaner | 2 |", "\n".join(keywords.render_check([row])))


class NotesTest(unittest.TestCase):
    def test_commits_since_tag(self):
        calls = []

        class R:
            def __init__(self, out):
                self.returncode, self.stdout, self.stderr = 0, out, ""

        def fake(cmd, **kw):
            calls.append(cmd)
            if "describe" in cmd:
                return R("v1.1\n")
            return R("abc1234\t2026-01-10\tAdd dark mode\ndef5678\t2026-01-09\tchore: bump deps\n")
        log = notes.commits_since("/repo", run=fake)
        self.assertEqual(log["since"], "v1.1")
        self.assertIn("v1.1..HEAD", calls[-1])
        self.assertEqual([c["internal"] for c in log["commits"]], [False, True])
        notes.commits_since("/repo", "2026-01-01", run=fake)
        self.assertIn("--since=2026-01-01", calls[-1])

    def test_check(self):
        results = {r["locale"]: r for r in notes.check({
            "en-US": "Dark mode.", "fr-FR": "Dark mode.", "en-GB": "Dark mode.", "de-DE": "", "it": "x" * 4001,
            "es-ES": "Modo oscuro. TODO"})}
        self.assertIn("same text as fr-FR (not translated?)", results["en-US"]["findings"])
        self.assertEqual(results["en-GB"]["findings"], ["same text as fr-FR (not translated?)"])
        self.assertIn("empty", results["de-DE"]["findings"])
        self.assertTrue(results["it"]["findings"][0].startswith("4001 characters"))
        self.assertIn("placeholder left in the text", results["es-ES"]["findings"])

    def test_load_notes_from_headings(self):
        path = os.path.join(tempfile.mkdtemp(), "notes.md")
        with open(path, "w", encoding="utf-8") as f:
            f.write("## en-US\nDark mode.\nFaster.\n\n## fr-FR\nMode sombre.\n")
        self.assertEqual(notes.load_notes(path), {"en-US": "Dark mode.\nFaster.", "fr-FR": "Mode sombre."})


class LaunchTest(unittest.TestCase):
    def test_x_length(self):
        self.assertEqual(launch.x_length("hello"), 5)
        self.assertEqual(launch.x_length("café"), 4)                      # accents weigh 1
        self.assertEqual(launch.x_length("写真"), 4)                      # CJK weighs 2
        self.assertEqual(launch.x_length("🚀"), 2)
        self.assertEqual(launch.x_length("👍🏽"), 2)                       # emoji + skin tone = one emoji
        self.assertEqual(launch.x_length("👩‍💻"), 2)                       # ZWJ sequence = one emoji
        self.assertEqual(launch.x_length("see https://example.com/a/very/long/path?x=1"), 4 + 23)
        self.assertEqual(launch.x_length("github.com/nicovlr/app-store-skills."), 23 + 1)
        self.assertEqual(launch.x_length("“quotes” — ok"), 13)

    def test_split_and_check(self):
        posts = launch.check_posts("one\n---\n" + "a" * 281 + "\n---\n\n")
        self.assertEqual([p["ok"] for p in posts], [True, False])
        path = os.path.join(tempfile.mkdtemp(), "thread.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write("short post\n---\nanother one")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["launch", "check", path]), 0)
        self.assertIn("post 2: 11/280 ok", out.getvalue())

    def test_facts(self):
        def fake(path, params):
            return {"results": [{"trackName": "Demo", "formattedPrice": "Free", "supportedDevices": ["iPhone15-iPhone15", "iPadPro11"],
                                 "fileSizeBytes": "12500000", "languageCodesISO2A": ["EN", "FR"],
                                 "trackViewUrl": "https://apps.apple.com/us/app/demo/id1?uo=4", "userRatingCount": 12}]}
        info = launch.facts("1", "us", fake)
        self.assertEqual(info["devices"], ["iPad", "iPhone"])
        self.assertEqual(info["size_mb"], 12.5)
        self.assertEqual(info["url"], "https://apps.apple.com/us/app/demo/id1")
        self.assertIsNone(launch.facts("1", "us", lambda p, q: {"results": []}))


class CliPackTest(unittest.TestCase):
    def setUp(self):
        self.tmp, self.path, self.cfg = loaded_config()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_referrers_and_wrapped_commands(self):
        out = io.StringIO()
        with redirect_stdout(out):
            # com.example.notes is unknown: the lookup is attempted; without network it stays unnamed
            import app_store_audit.fetch as F
            saved = F.itunes
            F.itunes = lambda path, params: {"results": [{"trackName": "Example Notes"}]}
            try:
                self.assertEqual(main(["referrers", "--config", self.path, "--percent-only"]), 0)
            finally:
                F.itunes = saved
            self.assertEqual(main(["wrapped", "--config", self.path, "--no-png", "--days", "3",
                                   "--out", os.path.join(self.tmp, "w")]), 0)
        text = out.getvalue()
        self.assertIn("Example Notes (`com.example.notes`)", text)
        self.assertIn("card: ", text)
        cache = os.path.join(self.cfg.data_dir, "_lookup", "bundles.json")
        with open(cache) as f:
            self.assertEqual(json.load(f), {"com.example.notes": "Example Notes"})


if __name__ == "__main__":
    unittest.main()
