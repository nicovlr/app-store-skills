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
import unittest.mock
from collections import Counter
from contextlib import redirect_stdout

from tests import FIXTURES
from tests.test_pipeline import APP, make_config
from app_store_audit import analysis as A
from app_store_audit import browser, config, keywords, launch, motion, notes, referrers, report, reviews, wrapped
from app_store_audit.cli import main

D = dt.date.fromisoformat


def loaded_config(**extra):
    tmp = tempfile.mkdtemp()
    path = make_config(tmp, **extra)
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


def assert_percent_only(test, svg_text):
    """Every number on a percent-only card is a percentage, a date, a week number, a day count, the repo link or
    the "#1" of "#1 referring app"."""
    for t in re.findall(r">([^<>]+)</t", svg_text):
        for _ in re.findall(r"\d+", t.replace(wrapped.REPO, "")):
            test.assertTrue("%" in t or re.search(r"(20\d\d|DAYS|JOURS|days|jours|day|WEEK|SEMAINE|Week|Semaine|J7|=|#1 |n°1 )", t), t)


FILM_WORDS = re.compile(r"(countries|pays|months|mois|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|janv|févr|"
                        r"mars|avr|mai|juin|juil|août|sept|oct|nov|déc)")


def assert_film_percent_only(test, data):
    """The same rule for an animated film: every text is checked, and every number it counts up to is a share, a
    duration, a search position, a multiple of an average day or a rating; a text may also count countries or
    months and name a day."""
    def walk(node, key=""):
        if key == "points":                         # the curve: whole percentages of its peak week
            test.assertTrue(all(y == int(y) for _, y in node), node)
            return
        if isinstance(node, dict):
            if isinstance(node.get("share"), float):  # two decimals: finer ones would give the counts away
                test.assertEqual(node["share"], round(node["share"], 2), node)
            if "num" in node:                       # never a volume
                test.assertTrue(node.get("suffix") in ("%", "\u202fmin", "\u202fs", "×") or node.get("prefix") == "#"
                                or (node.get("decimals") == 1 and node["num"] <= 5), node)
            for k, v in node.items():
                if k not in ("ui", "words"):        # fixed copy: button labels, "Your #1 referring app", "out of 5"
                    walk(v, k)
        elif isinstance(node, list):
            for v in node:
                walk(v, key)
        elif isinstance(node, str) and key not in ("accent", "repo", "file", "film", "lang", "icon", "date", "shots"):
            if not FILM_WORDS.search(node):
                assert_percent_only(test, f">{node}</t")
    walk(data)


class SkillStandardTest(unittest.TestCase):
    def test_frontmatter_follows_the_agent_skills_standard(self):
        """agentskills.io: what Codex, Cursor, Gemini CLI and the others load, beyond Claude Code."""
        import glob
        import re
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        found = sorted(glob.glob(os.path.join(root, "skills", "*", "SKILL.md")))
        self.assertEqual(len(found), 7)
        for path in found:
            with open(path, encoding="utf-8") as f:
                head = f.read().split("---")[1]
            fields = dict(re.findall(r"^([a-z-]+): (.*)$", head, re.M))
            folder = os.path.basename(os.path.dirname(path))
            self.assertEqual(fields["name"], folder)
            self.assertRegex(fields["name"], r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertLessEqual(len(fields["name"]), 64)
            self.assertTrue(1 <= len(fields["description"]) <= 1024, (folder, len(fields["description"])))
            self.assertLessEqual(len(fields.get("compatibility", "")), 500, folder)


class WrappedTest(unittest.TestCase):
    def setUp(self):
        self.tmp, self.path, self.cfg = loaded_config()
        # the fixtures hold a handful of downloads; the layout tests read every block, the small-app tests
        # (SmallAppTest) put the threshold back
        self.cfg.min_sample = 1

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
        assert_percent_only(self, svg)
        full = wrapped.card_data(self.cfg, self.cfg.apps[0], days=3, absolute=True)
        self.assertTrue(all("count" in s for s in full["sources"] if s["key"] != "other"))

    def test_write_without_browser(self):
        out = os.path.join(self.tmp, "card")
        paths = wrapped.write(self.cfg, self.cfg.apps[0], days=3, out_dir=out, png=False, lang="fr")
        self.assertTrue(os.path.exists(paths["html"]) and paths["html"].endswith("wrapped-last3-2026-01-07-fr.html"))
        with open(paths["html"], encoding="utf-8") as f:
            page = f.read()
        self.assertIn("Enregistrer l'image", page.replace("&#x27;", "'"))
        self.assertIn("Touchez pour commencer", page)          # the start screen: a tap lets the music play
        self.assertNotIn("http://", page.replace("http://www.w3.org", ""))      # nothing loaded from the network
        self.assertNotIn("https://", page)
        self.assertIn("D'où viennent", page)
        self.assertIn('<canvas id="film" width="1080" height="1350">', page)
        self.assertIn("function encode(", page)            # the page can make the MP4 itself
        self.assertIsNone(paths["png"])
        self.assertIsNone(paths["mp4"])
        with open(paths["svg"], encoding="utf-8") as f:
            assert_percent_only(self, f.read())

    def test_month_card_without_sales_says_since_when(self):
        self.cfg.vendor_number = ""          # Analytics only: downloads on Jan 9-11 (UTC)
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="en")
        self.assertEqual((card["period_start"], card["start"], card["end"]), ("2026-01-01", "2026-01-09", "2026-01-11"))
        self.assertTrue(card["partial"])
        self.assertEqual(card["since"], "2026-01-09")
        self.assertEqual(card["kicker"], "APP STORE WRAPPED · JANUARY 2026")
        self.assertNotIn("change", card["downloads"])          # December is not in the data: no comparison
        self.assertEqual(card["sources_window"], ["2026-01-09", "2026-01-11"])
        line = wrapped.date_line(card).replace("\u00a0", " ")     # no-break spaces keep the labels whole
        self.assertIn("data since Jan 9", line)
        self.assertIn("so far", line)
        assert_percent_only(self, wrapped.svg(card))

    def test_year_card_since_launch_and_best_month(self):
        ranks = os.path.join(self.cfg.app_dir(APP), "ranks")
        os.makedirs(ranks)
        with open(os.path.join(ranks, "2026-01-12.json"), "w") as f:
            json.dump({"date": "2026-01-12", "keywords": {}, "ratings": {}, "released": "2026-01-06"}, f)
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="year", lang="fr")
        self.assertTrue(card["since_launch"])
        self.assertEqual(card["start"], "2026-01-06")
        self.assertEqual(card["title"], "Wrapped 2026")
        self.assertIn("depuis le lancement", wrapped.date_line(card).replace("\u00a0", " "))
        self.assertIsNone(card["downloads"].get("change"))      # nothing to compare with before the launch
        self.assertFalse(any(t["key"] == "best_month" for t in card["all_tiles"]))   # a single month of data
        # a period that ends before the release has no card
        early = wrapped.card_data(self.cfg, self.cfg.apps[0], period="year", year=2025)
        self.assertIn("error", early)

    def test_absolute_card_shows_the_total(self):
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="all", absolute=True)
        self.assertEqual(card["tiles"][0]["key"], "total")
        self.assertEqual(card["tiles"][0]["value"], str(card["downloads"]["now"]))
        self.assertEqual(card["kicker"], "APP STORE WRAPPED · ALL YOUR DATA")

    def test_story_film(self):
        self.cfg.vendor_number = ""
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="en")
        film = motion.film_data(card, "story")
        self.assertEqual(motion.scene_count(film), len(film["scenes"]))
        self.assertEqual([s["name"] for s in film["scenes"]][::len(film["scenes"]) - 1], ["open", "finale"])
        self.assertEqual(motion.film_data(card, "card")["scenes"], [{"name": "card", "dur": 6.0}])
        self.assertFalse(film["accent_set"])
        self.assertTrue(motion.film_data(card, "story", "#00aa55")["accent_set"])
        self.assertEqual((film["width"], film["height"]), (1080, 1920))
        self.assertEqual(film["intro"]["big"], "Jan 2026")
        self.assertEqual(film["folio"]["right"], "App Store Wrapped Jan 2026")    # as short as every scene's
        self.assertEqual(film["repo"], wrapped.REPO)
        assert_film_percent_only(self, film)
        assert_film_percent_only(self, motion.film_data(card, "card"))
        self.assertIsNone(film["icon"])                       # no icon fetched yet
        icon = os.path.join(self.tmp, "icon.png")
        with open(icon, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\0" * 24)
        self.assertTrue(motion.film_data(dict(card, icon=icon), "card")["icon"].startswith("data:image/png;base64,"))
        shot = os.path.join(self.tmp, "shot-1.jpg")
        with open(shot, "wb") as f:
            f.write(b"\xff\xd8\xff\xe0jpeg")
        shots = [shot, icon + ".missing", shot, shot]
        self.assertEqual(len(motion.film_data(dict(card, shots=shots), "story")["shots"]), 2)   # three read, one gone
        self.assertTrue(motion.film_data(dict(card, shots=shots), "story")["shots"][0].startswith("data:image/jpeg"))
        self.assertEqual(motion.film_data(dict(card, shots=shots), "card")["shots"], [])  # the card does not use them
        with open(icon, "wb") as f:
            f.write(b"<svg/>")                                # not a PNG or JPEG: left out
        self.assertIsNone(motion.icon_data_url(icon))
        page = motion.page(card, film)
        # one bar per scene, and one more for the share slide that follows the finale
        self.assertEqual(page.count("<span><i></i></span>"), motion.scene_count(film) + 1)
        for control in ('id="prev"', 'id="next"', 'id="play"', 'id="mute"', 'class="pill"', '<body class="story">'):
            self.assertIn(control, page)                       # round controls around and on the story
        self.assertIn('aria-label="Next"', page)
        self.assertEqual(film["shots"], [])                   # no screenshots fetched: the story deals colour cards
        self.assertIn('<body class="card">', motion.page(card, motion.film_data(card, "card")))
        self.assertNotIn("</script><", page.split('id="wrapped-data">')[1].split("</script>")[0] + "x")
        out = os.path.join(self.tmp, "story")
        paths = wrapped.write(self.cfg, self.cfg.apps[0], period="month", out_dir=out, png=False, with_story=True)
        self.assertTrue(paths["html"].endswith("wrapped-2026-01.html"))
        self.assertEqual(paths["story"]["scenes"], motion.scene_count(film))
        self.assertTrue(os.path.exists(paths["story"]["html"]))

    def test_story_controls(self):
        """Every control of the story is in the page, labelled in the page's language; the swatches (the colour
        picker) are built by the script from the palette, with the same label."""
        for lang, words in (("en", ("Previous", "Next", "Pause", "Mute", "Save image", "Save video", "Share",
                                    "Replay", "Card colour", "Let&#x27;s go")),
                            ("fr", ("Précédent", "Suivant", "Pause", "Couper le son", "Enregistrer l&#x27;image",
                                    "Enregistrer la vidéo", "Partager", "Rejouer", "Couleur de la carte",
                                    "C&#x27;est parti"))):
            card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang=lang)
            page = motion.page(card, motion.film_data(card, "story"))
            for control in ("prev", "next", "play", "mute", "go", "png", "video", "share", "replay", "swatches",
                            "preview", "cover", "final", "status"):
                self.assertEqual(page.count(f'id="{control}"'), 1, control)
            self.assertIn('<button id="share" hidden>', page)     # shown by the script where Web Share exists
            for word in words:
                self.assertIn(word, page, word)
            for code in ("D.ui.colour", "D.ui.play", "D.ui.pause", "D.ui.mute", "D.ui.unmute", "D.ui.encoding",
                         "D.ui.silent", "ArrowRight", "ArrowLeft", "'m'", "navigator.share", "toBlob"):
                self.assertIn(code, page, code)

    def test_card_tiles(self):
        """The share card's tiles, packed on a 3 x 3 grid in order of interest; what does not fit is left out."""
        tiles, rows = motion.pack([{"span": 2, "k": "a"}, {"span": 2, "k": "b"}, {"span": 1, "k": "c"},
                                   {"span": 1, "k": "d"}, {"span": 2, "k": "e"}, {"span": 2, "k": "f"},
                                   {"span": 1, "k": "g"}])
        self.assertEqual([(x["k"], x["row"], x["col"]) for x in tiles],
                         [("a", 0, 0), ("c", 0, 2), ("b", 1, 0), ("d", 1, 2), ("e", 2, 0), ("g", 2, 2)])
        self.assertEqual(rows, [3, 3, 3])                                  # "f" had no room left
        self.assertEqual(motion.pack([]), ([], []))
        self.assertEqual(motion.pack([{"span": 1}] * 2)[1], [2])
        self.assertAlmostEqual(motion.rest_share([{"share": 0.34}, {"share": 0.18}, {"share": 0.09}]), 0.39)
        self.assertEqual(motion.rest_share([{"share": 0.7}, {"share": 0.31}]), 0.0)

        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="en")
        card["headline"] = {"value": "31 %", "text": "x", "kind": "referrer", "name": "ChatGPT", "label": "x"}
        card["facts"] = {
            "peak": {"date": "2026-01-14", "name": "Jan 14", "value": "14×", "text": "x", "label": "x"},
            "world": {"count": 9, "text": "", "label": "x", "top": [{"code": "US", "share": 0.3412, "value": "34 %"},
                                                                     {"code": "FR", "share": 0.18, "value": "18 %"}]},
            "rating": {"value": "4.8", "stars": 4.8, "text": "x", "label": "x"},
            "day_one": {"value": "17 min", "minutes": 17.0, "text": "x", "label": "x"},
            "rank": {"value": "#3", "term": "fotos", "country": "DE", "text": "x", "label": "x"}}
        film = motion.film_data(card, "story")
        tiles = film["poster"]["tiles"]
        self.assertEqual([(x["kind"], x["row"], x["col"]) for x in tiles],
                         [("ref", 0, 0), ("stat", 0, 2), ("stat", 1, 0), ("stat", 1, 1), ("stat", 1, 2),
                          ("bars", 2, 0)])
        self.assertEqual(film["poster"]["rows"], [3, 3, 2])
        self.assertEqual((tiles[0]["name"], tiles[0]["value"]["num"]), ("ChatGPT", 31.0))
        self.assertEqual([x["value"]["num"] for x in tiles if x["kind"] == "stat"], [14.0, 4.8, 17.0, 3.0])
        self.assertEqual(next(x for x in tiles if x["kind"] == "bars")["items"][0], {"code": "US", "share": 0.34,
                                                                                     "text": "34\u202f%"})
        self.assertEqual(next(x for x in tiles if x.get("sub"))["sub"], "“fotos”")
        world = next(f for f in film["facts"] if f["key"] == "world")
        self.assertEqual((world["rest"], world["rest_value"]["num"]), (0.48, 48.0))  # everyone else: 1 - 34 % - 18 %
        self.assertIn("rank", [s["name"] for s in film["scenes"]])        # the world no longer hides the rank
        assert_film_percent_only(self, film)
        absolute = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="en", absolute=True)
        total = next(x for x in motion.film_data(absolute, "card")["poster"]["tiles"] if x["kind"] == "total")
        self.assertEqual(total["value"]["text"], wrapped.fmt_int(absolute["downloads"]["now"], "en"))
        self.assertNotIn("total", [x["kind"] for x in film["poster"]["tiles"]])   # percentages only by default

    def test_year_film_positions(self):
        ranks = os.path.join(self.cfg.app_dir(APP), "ranks")
        os.makedirs(ranks)
        with open(os.path.join(ranks, "2026-01-12.json"), "w") as f:
            json.dump({"date": "2026-01-12", "keywords": {}, "ratings": {}, "released": "2026-01-06"}, f)
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="year", lang="fr")
        self.assertEqual(len(card["curve_x"]), len(card["curve"]))
        self.assertEqual(card["curve_x"], sorted(card["curve_x"]))
        self.assertTrue(0 <= card["curve_x"][0] and card["curve_x"][-1] == 1.0)
        film = motion.film_data(card, "story")
        self.assertEqual(film["intro"]["big"], "2026")
        self.assertEqual(film["outro"]["head"], ["Faites", "le vôtre."])
        self.assertIsNone(film["growth"])                   # two days of data: too short for a curve
        assert_film_percent_only(self, film)

    def test_facts(self):
        monday = dt.date(2026, 1, 5)
        weeks = [monday + dt.timedelta(days=i) for i in range(35)]          # five of every weekday
        flat = {x.isoformat(): 10 for x in weeks}
        self.assertIsNone(wrapped.best_weekday(flat, weeks))                # an even split has no best day
        sundays = dict(flat, **{x.isoformat(): 30 for x in weeks if x.weekday() == 6})
        day, share = wrapped.best_weekday(sundays, weeks)
        self.assertEqual(day, 6)
        self.assertAlmostEqual(share, 30 / 90)
        self.assertIsNone(wrapped.best_weekday(sundays, weeks[:21]))         # three Sundays are not enough
        extra = weeks + [weeks[-1] + dt.timedelta(days=1)]                  # a sixth Monday, same daily level
        self.assertIsNone(wrapped.best_weekday(dict(flat, **{extra[-1].isoformat(): 10}), extra))

        def row(version, n, kind="First-time download"):
            return {"Download Type": kind, "Platform Version": version, "Counts": str(n)}
        rows = [row("iOS 27.1", 40), row("iOS 26.5", 50), row("iOS 28.0", 2), row("iPadOS 27.1", 8),
                row("iOS 28.0", 90, "Redownload")]
        name, share = wrapped.newest_os(rows)
        self.assertEqual(name, "iOS 27")                                     # iOS 28 is 2 of 92: a beta, skipped
        self.assertAlmostEqual(share, 40 / 92)
        self.assertIsNone(wrapped.newest_os([row("Unknown", 5)]))

        self.assertEqual(wrapped.best_rank({"us:a": 12, "fr:c": 3, "de:b": 3, "us:d": "error: URLError",
                                            "gb:e": None}), (3, "b", "DE"))
        self.assertIsNone(wrapped.best_rank({"us:a": 12}))
        self.assertEqual((wrapped.fmt_duration(17.1), wrapped.fmt_duration(0.75)), ("17 min", "45 s"))

        self.assertEqual(motion.fact_counter("17 min"),
                         {"num": 17.0, "prefix": "", "suffix": "\u202fmin", "decimals": 0})
        self.assertEqual(motion.fact_counter("#3")["prefix"], "#")
        self.assertEqual(motion.fact_counter("21 %")["suffix"], "%")
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="en")
        card["facts"] = {"rank": {"value": "#3", "text": "in search", "label": "Search rank", "term": "fotos",
                                  "country": "DE"},
                         "weekday": {"value": "21 %", "text": "on a Sunday", "label": "Best day", "day": 6}}
        film = motion.film_data(card, "story")
        self.assertEqual([f["key"] for f in film["facts"]], ["rank"])      # the weekday is no longer told
        self.assertEqual(film["facts"][0]["term"], "fotos")
        names = [s["name"] for s in film["scenes"]]
        self.assertIn("rank", names)
        self.assertNotIn("weekday", names)
        assert_film_percent_only(self, film)

    def test_story_facts(self):
        """The takeoff, the biggest day, the rating, the quote and the personality, from synthetic numbers."""
        days = A.days_between(dt.date(2026, 3, 31), dt.date(2026, 12, 7))
        series = {x.isoformat(): 1 for x in days if x.month < 11}            # seven quiet months
        series.update({x.isoformat(): 40 for x in days if x.month == 11})   # then November
        series.update({x.isoformat(): 60 for x in days if x.month == 12})   # and a faster December
        series["2026-11-22"] = 400
        months = wrapped.month_shares(series, days)
        self.assertEqual([(m["month"], m["days"], m["whole"]) for m in months[:2]], [(3, 1, False), (4, 30, True)])
        self.assertAlmostEqual(sum(m["share"] for m in months), 1.0)
        up = wrapped.takeoff(months)
        total = sum(series.values())
        self.assertEqual((up["month"]["month"], up["quiet"]), (11, 7))      # March has 1 day: not a quiet month
        self.assertAlmostEqual(up["month"]["share"], (29 * 40 + 400) / total)
        fast = wrapped.faster(months, up["month"])
        self.assertEqual((fast["month"], fast["days"]), (12, 7))
        self.assertAlmostEqual(fast["share"], 7 * 60 / total)
        self.assertIsNone(wrapped.faster(months[:-1], up["month"]))        # November is the last month, and whole
        steady = {x.isoformat(): 5 for x in days}
        self.assertIsNone(wrapped.takeoff(wrapped.month_shares(steady, days)))
        loud = dict(series, **{x.isoformat(): 30 for x in days if x.month == 5})   # a busy May: no quiet start
        self.assertIsNone(wrapped.takeoff(wrapped.month_shares(loud, days)))

        day, share, times = wrapped.biggest_day(series, days)
        self.assertEqual(day, dt.date(2026, 11, 22))
        self.assertAlmostEqual(share, 400 / total)
        self.assertAlmostEqual(times, 400 / total * len(days))
        self.assertIsNone(wrapped.biggest_day(steady, days))               # no day stands out
        self.assertIsNone(wrapped.biggest_day(series, days[:10]))          # too short a period

        average, count, stores = wrapped.store_rating({"fr": [7, 4.86], "us": [5, 5], "de": [0, 0], "it": "x"})
        self.assertAlmostEqual(average, (7 * 4.86 + 5 * 5) / 12)
        self.assertEqual((count, stores), (12, 2))
        self.assertIsNone(wrapped.store_rating({"us": [4, 5]}))             # too few ratings
        self.assertIsNone(wrapped.store_rating({"us": [40, 3.6]}))          # nothing to boast about

        def review(title, territory="USA", rating=5, date="2026-11-20"):
            return {"title": title, "territory": territory, "rating": rating, "date": date, "body": ""}
        reviews = [review("Great"), review("Light, quick and handy", "FRA"), review("Gostei bastante disso", "BRA"),
                   review("LOVE THIS APP SO MUCH"), review("Not for me at all", rating=2),
                   review("Love it so much, thanks", date="2025-01-02")]
        start, end = dt.date(2026, 3, 31), dt.date(2026, 12, 7)
        self.assertEqual(wrapped.pick_quote(reviews, start, end, "en"),
                         {"text": "Light, quick and handy", "country": "FR"})
        self.assertEqual(wrapped.pick_quote(reviews + [review("Trier mes photos enfin", "FRA", date="2026-12-01")],
                                            start, end, "fr")["text"], "Trier mes photos enfin")
        self.assertIsNone(wrapped.pick_quote(reviews[:1] + reviews[3:], start, end, "en"))

        t = wrapped.TEXT["en"]
        facts = {"takeoff": {"quiet": 7, "value": "69 %", "month": "November"},
                 "world": {"count": 74, "top": [{"share": 0.2, "value": "20 %"}]},
                 "day_one": {"minutes": 17.0, "value": "17 min"}}
        found = wrapped.traits(facts, {"kind": "referrer", "name": "ChatGPT"}, {"App Store search": 0.1}, months, t)
        self.assertEqual([k for k, _ in found], ["rocket", "ai_pick", "globetrotter", "magnet"])
        self.assertEqual(found[1][1], "ChatGPT sends you more users than any other app.")
        crowded = {"world": {"count": 74, "top": [{"share": 0.4, "value": "40 %"}]},
                   "day_one": {"minutes": 4.0, "value": "4 min"}}
        self.assertEqual(wrapped.traits(crowded, {"kind": "change"}, {"App Store search": 0.1}, months, t), [])
        even = wrapped.month_shares(steady, days)
        self.assertEqual([k for k, _ in wrapped.traits({}, None, {"App Store search": 0.6}, even, t)],
                         ["search", "steady"])
        # the showcase, word of mouth and the local hero; links from an AI make the AI's pick instead
        local = {"world": {"count": 6, "top": [{"code": "FR", "share": 0.62, "value": "62 %"}]}}
        shares = {"App Store browse": 0.35, "App referrer": 0.3, "Web referrer": 0.15}
        found = wrapped.traits(local, None, shares, months, t)
        self.assertEqual([k for k, _ in found], ["showcase", "word_of_mouth", "local_hero"])
        self.assertEqual([w for _, w in found], ["35 % found you while browsing the App Store.",
                                                 "45 % arrived through a shared link.",
                                                 "{country}: 62 % of your users."])
        ai = wrapped.traits({}, {"kind": "referrer", "name": "ChatGPT"}, shares, months, t)
        self.assertEqual([k for k, _ in ai], ["ai_pick", "showcase"])
        # the newcomer only when nothing else fits
        fr = wrapped.TEXT["fr"]
        self.assertEqual(wrapped.traits({}, None, {}, months, fr, "2026-03-31", "fr"),
                         [("newcomer", "Lancée le 31 mars 2026.")])
        self.assertEqual(wrapped.traits({"world": {"count": 74, "top": [{"share": 0.4, "value": "40 %"}]}}, None, {},
                                        months, t, "2026-03-31")[0][1], "Launched on Mar 31, 2026, already in 74 countries.")
        self.assertNotIn("newcomer", [k for k, _ in wrapped.traits(facts, None, {}, months, t, "2026-03-31")])
        self.assertEqual(wrapped.traits({}, None, {}, months, t), [])

        self.assertEqual(motion.fact_counter("14×"), {"num": 14.0, "prefix": "", "suffix": "×", "decimals": 0})
        self.assertEqual(motion.fact_counter("4,9"),
                         {"num": 4.9, "prefix": "", "suffix": "", "decimals": 1, "point": ","})

    def test_persona_and_poster(self):
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="fr")
        card["headline"] = {"value": "54 %", "text": "x", "kind": "referrer", "name": "ChatGPT", "label": "x"}
        card["sources"] = [{"key": "referrer", "label": "x", "share": 0.5364}, {"key": "search", "label": "x",
                                                                                 "share": 0.0175}]
        card["facts"] = {
            "takeoff": {"value": "69 %", "month": "novembre", "quiet": 7, "head": "7 mois calmes. Puis novembre.",
                        "text": "x", "label": "Le décollage", "then": "", "before": "4 %",
                        "months": [{"year": 2026, "month": 4, "share": 0.0011, "days": 30, "whole": True}]},
            "world": {"count": 74, "text": "Téléchargée dans 74 pays.", "label": "x",
                      "top": [{"code": "FR", "share": 0.2, "value": "20 %"}]},
            "rating": {"value": "4,9", "stars": 4.957, "text": "de moyenne, dans 8 pays.", "label": "x",
                       "quote": {"text": "Light, quick and handy", "country": "FR"}},
            "day_one": {"value": "17 min", "minutes": 17.0, "text": "x", "label": "x"},
            "persona": {"key": "rocket", "name": "La Fusée", "why": "7 mois calmes, puis 69 % en novembre.",
                        "label": "x", "also": ["Le Chouchou des IA"]}}
        film = motion.film_data(card, "story")
        p = film["poster"]
        self.assertEqual(p["title"], "Demo App en " + motion.big_label(card, wrapped.TEXT["fr"]))
        self.assertEqual(p["persona"]["name"], "La Fusée")
        self.assertEqual(p["countries"]["codes"], ["FR"])
        self.assertEqual(p["sources"]["items"], ["Autres apps (ChatGPT)", "Recherche"])
        self.assertEqual([x["value"].get("num") for x in p["stats"]], [69.0, 54.0, 17.0, 4.9])
        self.assertEqual([x["star"] for x in p["stats"]], [False, False, False, True])
        # the page's data is what anyone can read in its source: shares as drawn, two decimals
        self.assertEqual([x["share"] for x in film["sources"]["items"]], [0.54, 0.02])
        self.assertEqual(next(f for f in film["facts"] if f["key"] == "takeoff")["months"][0]["share"], 0.0)
        assert_film_percent_only(self, film)
        names = [s["name"] for s in film["scenes"]]
        self.assertIn("takeoff", names)
        self.assertNotIn("month", names)                                  # the takeoff tells the year instead
        facts = {f["key"]: f for f in film["facts"]}
        self.assertEqual(facts["takeoff"]["before"]["num"], 4.0)          # the quiet months together
        self.assertEqual((facts["world"]["rest"], facts["world"]["rest_value"]["num"]), (0.8, 80.0))
        self.assertEqual(len(facts["persona"]["reel"]), len(motion.PERSONAS))   # the slot reel: every personality
        self.assertIn("La Fusée", facts["persona"]["reel"])
        self.assertEqual(film["words"], motion.WORDS["fr"])
        self.assertEqual(set(motion.WORDS["en"]), set(motion.WORDS["fr"]))   # every word of the story in French too
        self.assertIsNone(film["months"])                                  # no month list: no best-month bands
        card["best_month"] = {"year": 2026, "month": 11, "share": 0.6912}
        card["months"] = [{"year": 2025, "month": 11, "label": "nov", "name": "novembre", "share": 0.1012},
                          {"year": 2026, "month": 10, "label": "oct", "name": "octobre", "share": 0.2076},
                          {"year": 2026, "month": 11, "label": "nov", "name": "novembre", "share": 0.6912}]
        months = motion.film_data(card, "story")["months"]
        self.assertEqual([(m["share"], m["best"]) for m in months["items"]],
                         [(0.1, False), (0.21, False), (0.69, True)])       # the best by year and month, not by name
        self.assertEqual((months["month"], months["value"]["num"]), ("novembre", 69.0))
        assert_film_percent_only(self, film)

    def test_timeline(self):
        """The story's scenes: on the 120 BPM grid, in play order, the most interesting first within the budget."""
        everything = {name: True for name in motion.KEEP if name not in ("month", "rank")}
        full = motion.timeline(everything)
        self.assertEqual([s["name"] for s in full], [n for n in motion.PLAY if n not in ("month", "rank")])
        total = sum(s["dur"] for s in full)
        self.assertTrue(40 <= total <= 50, total)                     # slow enough to read every scene
        for seconds in motion.SCENE_SECONDS.values():
            self.assertEqual(seconds % motion.BEAT, 0)                    # every cut falls on a beat
        for seconds in motion.SCENE_SECONDS.values():
            self.assertEqual(seconds % motion.BAR, 0)                     # whole bars: each scene starts on a downbeat
        self.assertEqual(sum(s["dur"] for s in motion.timeline(dict(everything, rank=True))), motion.BUDGET)
        self.assertEqual(motion.timeline({}), [{"name": "open", "dur": 4.0}, {"name": "finale", "dur": 8.0}])
        self.assertEqual([s["name"] for s in motion.timeline({"rank": True, "headline": True})],
                         ["open", "headline", "rank", "finale"])
        budget, motion.BUDGET = motion.BUDGET, 30.0                       # room for three scenes: the first of KEEP
        try:
            self.assertEqual([s["name"] for s in motion.timeline(everything)],
                             ["open", "takeoff", "headline", "persona", "finale"])
        finally:
            motion.BUDGET = budget
        card = wrapped.card_data(self.cfg, self.cfg.apps[0], period="month", lang="en")
        card["headline"] = {"value": "54 %", "text": "of new users", "kind": "referrer", "name": "ChatGPT",
                            "label": "Top referrer"}
        card["sources"] = [{"key": "referrer", "label": "Links in other apps", "share": 0.54}]
        film = motion.film_data(card, "story")
        self.assertEqual((film["pace"], motion.film_data(card, "card")["pace"]), (1.0, 1.0))
        self.assertEqual(film["headline"]["tease"], wrapped.TEXT["en"]["story_sources"])
        self.assertTrue(film["headline"]["window"])                       # the dates the share covers
        card["headline"]["kind"] = "change"
        self.assertEqual(motion.film_data(card, "story")["headline"]["tease"], "")

    def test_counter_and_ticks(self):
        self.assertEqual(motion.counter("54 %"), {"num": 54.0, "prefix": "", "suffix": "%", "decimals": 0})
        self.assertEqual(motion.counter("+1434 %")["prefix"], "+")
        self.assertEqual(motion.counter("−12 %")["prefix"], "−")
        self.assertEqual(motion.counter("Nov"), {"text": "Nov"})
        card = {"lang": "en", "kind": "year"}
        span = [dt.date(2026, 3, 31), dt.date(2026, 12, 7)]
        labels = [tk["label"] for tk in motion.ticks(card, span)]
        self.assertEqual(labels, ["Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"])
        self.assertEqual(motion.fraction(dt.date(2026, 12, 7), span), 1.0)
        self.assertEqual([tk["label"] for tk in motion.ticks({"lang": "en", "kind": "month"},
                                                            [dt.date(2026, 11, 1), dt.date(2026, 11, 30)])],
                         ["Nov 1", "Nov 30"])
        self.assertEqual(motion.tight({"a": ["69 % of"]}), {"a": ["69\u202f% of"]})

    def test_write_with_a_browser(self):
        """The browser saves one PNG per scene and an MP4 per film; a failed export falls back to the static card."""
        def fake_export(jobs, video=True):
            for job in jobs:
                job["made_pngs"] = job["pngs"]
                job["made_mp4"] = job["mp4"] if video else None
                job["audio"] = "aac" if video else None
            return {"error": None}
        out = os.path.join(self.tmp, "browser")
        paths = wrapped.write(self.cfg, self.cfg.apps[0], period="month", out_dir=out, with_story=True,
                              export=fake_export, accent="#00AA55")
        self.assertTrue(paths["png"].endswith("wrapped-2026-01.png"))
        self.assertTrue(paths["mp4"].endswith("wrapped-2026-01.mp4"))
        self.assertEqual(len(paths["story"]["pngs"]), paths["story"]["scenes"])
        self.assertTrue(paths["story"]["mp4"].endswith("-story.mp4"))
        self.assertEqual((paths["mp4_audio"], paths["story"]["mp4_audio"]), ("aac", "aac"))
        with open(paths["html"], encoding="utf-8") as f:
            self.assertIn('"accent": "#00AA55"', f.read())
        paths = wrapped.write(self.cfg, self.cfg.apps[0], period="month", out_dir=out, video=False,
                              export=fake_export, accent="red")             # not #RRGGBB: the default
        self.assertIsNone(paths["mp4"])
        with open(paths["svg"], encoding="utf-8") as f:
            self.assertIn(wrapped.ACCENT, f.read())

    def test_png_size_reader(self):
        path = os.path.join(self.tmp, "x.png")
        with open(path, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + (1080).to_bytes(4, "big") + (1350).to_bytes(4, "big"))
        self.assertEqual(wrapped.png_size(path), (1080, 1350))
        self.assertIsNone(wrapped.png_size(os.path.join(self.tmp, "missing.png")))


class BrowserPipeTest(unittest.TestCase):
    """The DevTools messages over the two pipes, without starting a browser."""

    def make(self):
        b = browser.Browser.__new__(browser.Browser)
        to_browser_r, b._out = os.pipe()
        b._in, from_browser_w = os.pipe()
        b._buf, b._seen, b._id, b.session, b.timeout = bytearray(), 0, 0, "S1", 5
        return b, to_browser_r, from_browser_w

    def test_call_skips_events_and_matches_its_id(self):
        b, sent, reply = self.make()
        try:
            os.write(reply, b'{"method":"Page.loadEventFired"}\0{"id":7,"result":{}}\0')
            os.write(reply, b'{"id":1,"result":{"result":{"value":42}}}\0')
            self.assertEqual(b.evaluate("6*7"), 42)
            message = json.loads(os.read(sent, 4096).split(b"\0")[0])
            self.assertEqual((message["id"], message["method"], message["sessionId"]), (1, "Runtime.evaluate", "S1"))
            self.assertTrue(message["params"]["awaitPromise"])
            big = "x" * 3_000_000                 # a video arrives as one long message, in many reads
            os.set_blocking(reply, True)
            import threading
            writer = threading.Thread(target=lambda: os.write(reply, json.dumps(
                {"id": 2, "result": {"result": {"value": big}}}).encode() + b"\0"))
            writer.start()
            self.assertEqual(len(b.evaluate("video()")), len(big))
            writer.join()
            os.write(reply, b'{"id":3,"error":{"message":"No target"}}\0')
            with self.assertRaises(browser.BrowserError):
                b.call("Page.navigate")
            os.write(reply, b'{"id":4,"result":{"exceptionDetails":{"text":"boom"}}}\0')
            with self.assertRaises(browser.BrowserError):
                b.evaluate("throw 1")
        finally:
            for fd in (b._out, b._in, sent, reply):
                os.close(fd)

    def test_frames_and_timeout(self):
        self.assertEqual(browser.frames(b'{"id":1}\0{"id":2}\0'), [{"id": 1}, {"id": 2}])
        b, sent, reply = self.make()
        try:
            with self.assertRaises(browser.BrowserError):
                b.call("Browser.getVersion", timeout=0.2)
        finally:
            for fd in (b._out, b._in, sent, reply):
                os.close(fd)


class PeriodTest(unittest.TestCase):
    D = staticmethod(D)

    def resolve(self, kind, first, last, **kw):
        return wrapped.resolve_period(kind, self.D(first), self.D(last), **kw)

    def test_month(self):
        p = self.resolve("month", "2026-03-01", "2026-12-07")      # December is not over: November
        self.assertEqual((p["start"], p["end"], p["partial"]), (self.D("2026-11-01"), self.D("2026-11-30"), False))
        self.assertEqual(p["prev"], (self.D("2026-10-01"), self.D("2026-10-31")))
        self.assertEqual(p["slug"], "2026-11")
        p = self.resolve("month", "2026-03-01", "2026-12-07", month="2026-12")   # this month so far
        self.assertTrue(p["partial"])
        self.assertEqual(p["prev"], (self.D("2026-11-01"), self.D("2026-11-07")))   # the same days
        p = self.resolve("month", "2026-12-01", "2026-12-07")      # no complete month in the data
        self.assertEqual(p["start"], self.D("2026-12-01"))
        p = self.resolve("month", "2026-03-01", "2026-11-30")      # last day of the month: that month
        self.assertEqual((p["start"], p["partial"]), (self.D("2026-11-01"), False))
        p = self.resolve("month", "2026-03-01", "2026-03-31", month="2026-01")
        self.assertEqual(p["prev"], (self.D("2025-12-01"), self.D("2025-12-31")))
        self.assertIsNone(self.resolve("month", "2026-03-01", "2026-12-07", month="2027-01"))

    def test_week(self):
        p = self.resolve("week", "2026-03-01", "2026-12-09")       # a Wednesday: the week that ended on Sunday 6
        self.assertEqual((p["start"], p["end"]), (self.D("2026-11-30"), self.D("2026-12-06")))
        self.assertEqual(p["slug"], "2026-W49")
        self.assertEqual(p["prev"], (self.D("2026-11-23"), self.D("2026-11-29")))
        p = self.resolve("week", "2026-03-01", "2026-12-09", week="2026-W50")
        self.assertEqual((p["start"], p["end"], p["partial"]), (self.D("2026-12-07"), self.D("2026-12-09"), True))
        self.assertEqual(p["prev"], (self.D("2026-11-30"), self.D("2026-12-02")))
        p = self.resolve("week", "2026-12-08", "2026-12-09")       # no complete week yet
        self.assertEqual(p["start"], self.D("2026-12-07"))

    def test_year_all_and_days(self):
        p = self.resolve("year", "2026-03-31", "2026-12-07")
        self.assertEqual((p["start"], p["end"], p["partial"]), (self.D("2026-01-01"), self.D("2026-12-07"), True))
        self.assertEqual(p["prev"], (self.D("2025-01-01"), self.D("2025-12-07")))
        p = self.resolve("year", "2026-03-31", "2027-01-05")       # early January: last year
        self.assertEqual((p["start"], p["end"], p["partial"]), (self.D("2026-01-01"), self.D("2026-12-31"), False))
        p = self.resolve("all", "2026-03-31", "2026-12-07")
        self.assertEqual((p["start"], p["prev"]), (self.D("2026-03-31"), None))
        p = self.resolve("days", "2026-03-31", "2026-12-07", days=30)
        self.assertEqual((p["start"], p["prev"]), (self.D("2026-11-08"), (self.D("2026-10-09"), self.D("2026-11-07"))))
        with self.assertRaises(ValueError):
            self.resolve("quarter", "2026-03-31", "2026-12-07")

    def test_weekly_sums_and_dates(self):
        self.assertEqual(wrapped.weekly_sums(list(range(10))), [sum(range(3, 10))])
        self.assertEqual(wrapped.fmt_range(self.D("2026-11-01"), self.D("2026-11-30"), "fr"), "1er nov. – 30 nov. 2026")
        self.assertEqual(wrapped.fmt_range(self.D("2026-03-31"), self.D("2026-12-07"), "en"), "Mar 31 – Dec 7, 2026")
        self.assertEqual(wrapped.fmt_int(12345, "fr"), "12\u202f345")
        # a range across New Year names both years
        self.assertEqual(wrapped.fmt_range(self.D("2025-12-09"), self.D("2026-12-08"), "en"), "Dec 9, 2025 – Dec 8, 2026")
        self.assertEqual(wrapped.fmt_range(self.D("2025-12-29"), self.D("2026-01-04"), "fr"), "29 déc. 2025 – 4 janv. 2026")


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
        self.assertEqual(launch.x_length("#️⃣"), 2)                       # a keycap is one emoji
        self.assertEqual(launch.x_length("1️⃣2⃣"), 4)                      # with or without the variation selector
        self.assertEqual(launch.x_length("#1"), 2)                        # plain characters stay 1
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
        self.tmp, self.path, self.cfg = loaded_config(min_sample=1)     # the fixtures hold a handful of downloads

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

    def test_wrapped_periods_and_story_command(self):
        out = io.StringIO()
        folder = os.path.join(self.tmp, "w")
        with redirect_stdout(out):
            self.assertEqual(main(["wrapped", "--config", self.path, "--no-png", "--year", "2026", "--story",
                                   "--percent-only", "--lang", "fr", "--out", folder]), 0)
            self.assertEqual(main(["wrapped", "--config", self.path, "--no-png", "--month", "2026-13"]), 2)
            self.assertEqual(main(["wrapped", "--config", self.path, "--no-png", "--year", "2030"]), 1)
        text = out.getvalue()
        self.assertIn("wrapped-2026-fr.html", text)
        self.assertIn("story: ", text)
        self.assertTrue(os.path.exists(os.path.join(folder, "wrapped-2026-fr-story.html")))
        self.assertRegex(text, r"story: .*wrapped-2026-fr-story\.html \(\d scenes, 1080x1920\)")
        self.assertIn("png:   not rendered (--no-png)", text)
        self.assertIn('"kind": "year"', text)
        self.assertIn("No card:", text)


SALES_HEADER = "\t".join(["Provider", "Provider Country", "SKU", "Developer", "Title", "Version",
                          "Product Type Identifier", "Units", "Developer Proceeds", "Begin Date", "End Date",
                          "Customer Currency", "Country Code", "Currency of Proceeds", "Apple Identifier",
                          "Customer Price", "Promo Code", "Parent Identifier", "Subscription", "Period", "Category",
                          "CMB", "Device", "Supported Platforms", "Proceeds Reason", "Preserved Pricing", "Client",
                          "Order Type"])


def sales_config(per_day, first, last):
    """A config whose only data is Sales reports, from `first` to `last`: per_day(date) -> {country: first-time
    downloads of the demo app}; a day without any is a .none file, as Apple sends no report for it."""
    tmp = tempfile.mkdtemp()
    path = make_config(tmp)
    cfg = config.load(path, env={})
    folder = cfg.sales_dir()
    os.makedirs(folder, exist_ok=True)
    cols = SALES_HEADER.split("\t")
    for day in A.days_between(D(first), D(last)):
        counts = {c: n for c, n in per_day(day).items() if n}
        if not counts:
            open(os.path.join(folder, day.isoformat() + ".none"), "w").close()
            continue
        lines = [SALES_HEADER]
        for country, n in counts.items():
            row = dict.fromkeys(cols, "")
            row.update({"Provider": "APPLE", "SKU": "demo.app", "Title": "Demo App", "Product Type Identifier": "1",
                        "Units": str(n), "Begin Date": day.strftime("%m/%d/%Y"), "End Date": day.strftime("%m/%d/%Y"),
                        "Country Code": country, "Apple Identifier": APP, "Device": "iPhone"})
            lines.append("\t".join(row[c] for c in cols))
        with open(os.path.join(folder, day.isoformat() + ".tsv"), "w") as f:
            f.write("\n".join(lines) + "\n")
    return tmp, path, cfg


def keys(card):
    return [t["key"] for t in card["all_tiles"]]


class SmallAppTest(unittest.TestCase):
    """Apps unlike the one the Wrapped was first made with: tiny, stopped, in one country, launched last week."""

    def make(self, per_day, first="2026-01-01", last="2026-03-31"):
        tmp, path, cfg = sales_config(per_day, first, last)
        self.addCleanup(shutil.rmtree, tmp)
        return path, cfg

    def test_a_period_without_downloads_has_no_card(self):
        path, cfg = self.make(lambda d: {"US": 30} if d.month == 1 else {})
        card = wrapped.card_data(cfg, cfg.apps[0], period="month", month="2026-02")
        self.assertEqual(card["error"], "no first-time download during this period")
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["wrapped", "--config", path, "--no-png", "--month", "2026-02"]), 1)
        self.assertIn("No card: no first-time download", out.getvalue())

    def test_a_handful_of_downloads_shows_no_share(self):
        # 13 downloads in three months: every share would be a count in disguise
        path, cfg = self.make(lambda d: {"FR": 1} if d.day in (3, 9, 17, 21) and d.month <= 3 and d.day % 2
                                         else {"MX": 1} if d.day in (12, 24) else {})
        card = wrapped.card_data(cfg, cfg.apps[0], period="year", year=2026)
        self.assertLess(card["downloads"]["now"], cfg.min_sample)
        self.assertEqual(keys(card), [])                     # no change, no best month, no countries
        self.assertEqual(card["curve"], [])                  # each download would be a step of the curve
        self.assertIsNone(card["headline"])
        self.assertNotIn("weekday", card["facts"])
        self.assertNotIn("months", card)
        week = wrapped.card_data(cfg, cfg.apps[0], period="week", week="2026-W12")
        self.assertNotIn("change", week["downloads"])        # never "−100 %" from two downloads to none
        self.assertNotIn("persona", card["facts"])           # nor "steady" from months of one download each
        # with nothing left to show there is no card, and the user is told to try a longer period
        self.assertIn("too few first-time downloads", card["error"])
        self.assertIn("--period all", card["error"])
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(["wrapped", "--config", path, "--no-png", "--year", "2026"]), 1)
        self.assertIn("No card: too few first-time downloads", out.getvalue())

    def test_a_change_needs_enough_downloads_now(self):
        # 10 a day, then 3 in the whole last week: −96 % from three downloads is not a figure to post
        path, cfg = self.make(lambda d: {"US": 10} if d < D("2026-03-02") else {"US": 1} if d.day in (2, 4, 6) else {})
        card = wrapped.card_data(cfg, cfg.apps[0], period="week", week="2026-W10")
        self.assertNotIn("change", card["downloads"])

    def test_the_personality_needs_enough_sources(self):
        # 3 first downloads, all from search, in the Analytics: never "100 % found you by searching"
        path, cfg = self.make(lambda d: {"US": 10}, last="2026-01-12")
        shutil.copytree(os.path.join(FIXTURES, "analytics"), os.path.join(cfg.app_dir(APP), "analytics"))
        card = wrapped.card_data(cfg, cfg.apps[0], period="days", days=10)
        self.assertNotIn(card["facts"].get("persona", {}).get("key"), ("search", "showcase", "word_of_mouth"))

    def test_a_change_needs_a_base(self):
        # 2 a day in week 9, then 10 a day: +400 % from 14 downloads is noise; from 21 or more it is a change
        path, cfg = self.make(lambda d: {"US": 2 if d < D("2026-03-02") else 10})
        card = wrapped.card_data(cfg, cfg.apps[0], period="week", week="2026-W10")
        self.assertNotIn("change", card["downloads"])
        path, cfg = self.make(lambda d: {"US": 3 if d < D("2026-03-02") else 10})
        card = wrapped.card_data(cfg, cfg.apps[0], period="week", week="2026-W10")
        self.assertEqual(round(card["downloads"]["change"]), 233)
        self.assertEqual(card["tiles"][0]["value"], "+233 %")

    def test_a_flat_week_has_no_zero_tile(self):
        path, cfg = self.make(lambda d: {"US": 10})
        card = wrapped.card_data(cfg, cfg.apps[0], period="week", week="2026-W10")
        self.assertEqual(card["downloads"]["change"], 0)
        self.assertNotIn("change", keys(card))
        self.assertIsNone(card["headline"])

    def test_top_countries_need_more_than_three(self):
        path, cfg = self.make(lambda d: {"US": 5, "FR": 3, "DE": 2})
        card = wrapped.card_data(cfg, cfg.apps[0], period="month", month="2026-02")
        self.assertNotIn("countries", keys(card))            # the top three of three: always 100 %
        path, cfg = self.make(lambda d: {"US": 5, "FR": 3, "DE": 1, "JP": 1})
        card = wrapped.card_data(cfg, cfg.apps[0], period="month", month="2026-02")
        tile = next(t for t in card["all_tiles"] if t["key"] == "countries")
        self.assertEqual(tile["value"], "90 %")

    def test_one_country_has_no_ranking_scene(self):
        path, cfg = self.make(lambda d: {"JP": 4})
        card = wrapped.card_data(cfg, cfg.apps[0], period="year", year=2026)
        self.assertEqual(card["facts"]["world"]["count"], 1)
        film = motion.film_data(card, "story")
        self.assertNotIn("world", [f["key"] for f in film["facts"]])
        self.assertNotIn("world", [s["name"] for s in film["scenes"]])
        self.assertEqual(film["poster"]["countries"]["codes"], ["JP"])    # the share card still names it
        path, cfg = self.make(lambda d: {"JP": 4, "US": 2, "FR": 1})
        card = wrapped.card_data(cfg, cfg.apps[0], period="year", year=2026)
        card["facts"]["world"]["count"] = None               # what the public demo leaves out
        self.assertIn("world", [f["key"] for f in motion.film_data(card, "story")["facts"]])

    def test_last_days_of_an_app_launched_during_them(self):
        path, cfg = self.make(lambda d: {"US": 10} if d >= D("2026-03-27") else {})
        ranks = os.path.join(cfg.app_dir(APP), "ranks")
        os.makedirs(ranks)
        with open(os.path.join(ranks, "2026-03-31.json"), "w") as f:
            json.dump({"keywords": {}, "ratings": {"us": [12, 4.8]}, "released": "2026-03-27"}, f)
        card = wrapped.card_data(cfg, cfg.apps[0], period="days", days=30)
        self.assertEqual((card["kicker"], card["title"]), ("APP STORE WRAPPED · LAST 5 DAYS", "Last 5 days"))
        self.assertEqual(motion.big_label(card, wrapped.TEXT["en"]), "5 days")
        self.assertEqual(card["facts"]["rating"]["text"], "average rating.")    # one storefront: no "1 countries"

    def test_sources_of_the_last_days_come_from_those_days(self):
        # downloads stopped on Feb 15; the Analytics Reports end on Jan 11: the last 30 days have no sources
        path, cfg = self.make(lambda d: {"US": 10} if d <= D("2026-02-15") else {"US": 1} if d.day == 20 else {})
        shutil.copytree(os.path.join(FIXTURES, "analytics"), os.path.join(cfg.app_dir(APP), "analytics"))
        cfg.min_sample = 1
        card = wrapped.card_data(cfg, cfg.apps[0], period="days", days=30)
        self.assertEqual((card["start"], card["end"]), ("2026-03-02", "2026-03-31"))
        self.assertEqual(card["sources"], [])
        self.assertNotIn("sources_window", card)
        january = wrapped.card_data(cfg, cfg.apps[0], period="month", month="2026-01")
        self.assertTrue(january["sources"])                   # a calendar period keeps the part it covers

    def test_sources_need_enough_first_downloads(self):
        path, cfg = self.make(lambda d: {"US": 10}, last="2026-01-12")
        shutil.copytree(os.path.join(FIXTURES, "analytics"), os.path.join(cfg.app_dir(APP), "analytics"))
        card = wrapped.card_data(cfg, cfg.apps[0], period="days", days=10)
        self.assertEqual(card["sources"], [])                 # the fixtures hold fewer than 20 first downloads
        cfg.min_sample = 1
        self.assertTrue(wrapped.card_data(cfg, cfg.apps[0], period="days", days=10)["sources"])

    def test_quotes_in_japanese_and_chinese(self):
        reviews = [{"rating": 5, "title": "とても使いやすいアプリです", "date": "2026-02-01", "territory": "JPN"},
                   {"rating": 5, "title": "最高", "date": "2026-02-02", "territory": "JPN"},
                   {"rating": 5, "title": "非常好用的应用", "date": "2026-01-01", "territory": "CHN"}]
        quote = wrapped.pick_quote(reviews, D("2026-01-01"), D("2026-03-31"), "en")
        self.assertEqual(quote, {"text": "とても使いやすいアプリです", "country": "JP"})
        self.assertIsNone(wrapped.pick_quote(reviews[1:2], D("2026-01-01"), D("2026-03-31"), "en"))   # too short
        self.assertTrue(wrapped.is_dense("非常好用") and not wrapped.is_dense("좋은 앱") and not wrapped.is_dense("Great"))

    def test_svg_card_fits_long_names_and_titles(self):
        path, cfg = self.make(lambda d: {"US": 10, "FR": 5})
        card = wrapped.card_data(cfg, cfg.apps[0], period="all", lang="fr")
        card["app"] = "とても長い名前のアプリケーションです本当に"
        svg = wrapped.svg(card)
        name = re.search(r'<text x="80" y="96"[^>]*>([^<]*)</text>', svg).group(1)
        self.assertTrue(name.endswith("…"))
        self.assertLessEqual(wrapped.text_width(name, 24, 0.72),
                             920 - wrapped.text_width(card["kicker"].replace(" · ", " ").upper(), 24, 0.72) - 40)
        title = re.search(r'font-size="(\d+)"[^>]*>Toutes vos données<', svg)
        self.assertLessEqual(int(title.group(1)), 90)         # 150 px would run off the card

    def test_story_words_in_both_languages(self):
        for lang in ("en", "fr"):
            words = motion.WORDS[lang]
            self.assertTrue(words["review_pill"] and words["colon"].endswith(": "))
        self.assertEqual(motion.WORDS["fr"]["colon"], " : ")   # French sets a space before the colon
        with open(os.path.join(os.path.dirname(motion.__file__), "motion.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("Intl.Segmenter", js)                  # names drawn by grapheme: an emoji is one letter
        self.assertIn("JOINED.test(name)", js)               # Arabic, Hebrew, Devanagari, Thai: whole words
        self.assertIn("v ? WD.rating_pill : WD.review_pill", js)   # no average shown: no "average rating" pill
        self.assertNotIn("+ ': ' +", js)                      # every colon goes through WD.colon


class SmallAppCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp, self.path, self.cfg = loaded_config(min_sample=1)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def run_main(self, *args):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(args))
        return code, out.getvalue()

    def test_app_name_with_spaces_and_days(self):
        code, _ = self.run_main("wrapped", "--config", self.path, "--app", "  Demo App ", "--no-png", "--days", "3",
                                "--out", os.path.join(self.tmp, "w"))
        self.assertEqual(code, 0)
        for bad in ("0", "-5", "x"):
            with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), \
                    unittest.mock.patch("sys.stderr", io.StringIO()):
                main(["wrapped", "--config", self.path, "--days", bad])

    def test_referrers_without_analytics(self):
        shutil.rmtree(os.path.join(self.cfg.app_dir(APP), "analytics"))
        code, text = self.run_main("referrers", "--config", self.path)
        self.assertEqual(code, 1)
        self.assertIn("create-request --yes", text)          # no request found: say how to get reports
        code, text = self.run_main("referrers", "--config", self.path, "--json")
        self.assertIn("create-request", json.loads(text)["error"])
        with open(os.path.join(self.cfg.app_dir(APP), "state.json"), "w") as f:
            json.dump({"analytics_request_id": "x"}, f)
        code, text = self.run_main("referrers", "--config", self.path)
        self.assertIn("run `fetch`", text)
        self.assertNotIn("create-request", text)

    def test_broken_files_in_the_data_folder(self):
        folder = self.cfg.app_dir(APP)
        os.makedirs(os.path.join(folder, "ranks"))
        for name, body in (("2026-01-10.json", "null"), ("2026-01-11.json", "[]"),
                           ("2026-01-12.json", '{"keywords": {}, "ratings": {}}'), ("2026-01-13.json", '{"keywo')):
            with open(os.path.join(folder, "ranks", name), "w") as f:
                f.write(body)
        with open(os.path.join(folder, "reviews.json"), "w") as f:
            json.dump([{"date": "2026-01-15", "rating": 2, "title": "No id", "body": "x"}, "junk"], f)
        d = report.AppData(self.cfg, self.cfg.apps[0])
        self.assertEqual([day for day, _ in d.ranks], ["2026-01-12"])       # null, [] and a cut one are skipped
        self.assertEqual(len(d.reviews), 1)
        self.assertIn("- `?` 2026-01-15", "\n".join(report.section_reviews(d)))
        code, _ = self.run_main("report", "--config", self.path)
        self.assertEqual(code, 0)
        with open(os.path.join(folder, "reviews.json"), "w") as f:
            f.write('{"truncated": ')
        code, text = self.run_main("report", "--config", self.path)
        self.assertEqual(code, 1)
        self.assertIn("reviews.json is not valid JSON", text)
        code, text = self.run_main("wrapped", "--config", self.path, "--no-png", "--out", os.path.join(self.tmp, "w"))
        self.assertEqual((code, text.split(":")[0]), (1, "data"))           # the same message from every command
        with open(os.path.join(folder, "reviews.json"), "w") as f:
            json.dump({"not": "a list"}, f)
        self.assertIsNone(report.AppData(self.cfg, self.cfg.apps[0]).reviews)


if __name__ == "__main__":
    unittest.main()
