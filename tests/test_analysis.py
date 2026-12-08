import datetime as dt
import os
import unittest
from fractions import Fraction
from math import comb

from tests import FIXTURES
from app_store_audit import analysis as A

APP = "1234567890"
D = dt.date.fromisoformat


def analytics(name):
    return A.latest_by_date(os.path.join(FIXTURES, "analytics", name), APP)


class CellsTest(unittest.TestCase):
    def test_empty_cells_are_zero(self):
        self.assertEqual(A.num(""), 0)
        self.assertEqual(A.num(None), 0)
        self.assertEqual(A.num("  "), 0)
        self.assertEqual(A.num("12"), 12)
        self.assertEqual(A.num("12.0"), 12)
        self.assertEqual(A.num("n/a"), 0)

    def test_session_row_with_empty_devices_counts_one_device(self):
        self.assertEqual(A.devices({"Sessions": "3", "Unique Devices": ""}), 1)
        self.assertEqual(A.devices({"Sessions": "0", "Unique Devices": ""}), 0)
        self.assertEqual(A.devices({"Sessions": "9", "Unique Devices": "4"}), 4)


class TimeZoneTest(unittest.TestCase):
    def test_pacific_and_utc_yesterday_differ_in_the_evening_pacific(self):
        now = dt.datetime(2026, 1, 10, 5, 0, tzinfo=dt.timezone.utc)   # 21:00 on Jan 9 in California
        self.assertEqual(A.utc_yesterday(now), D("2026-01-09"))
        self.assertEqual(A.pacific_yesterday(now), D("2026-01-08"))

    def test_pacific_daylight_saving_time(self):
        before = dt.datetime(2026, 7, 10, 6, 30, tzinfo=dt.timezone.utc)   # 23:30 PDT on Jul 9
        after = dt.datetime(2026, 7, 10, 7, 30, tzinfo=dt.timezone.utc)    # 00:30 PDT on Jul 10
        self.assertEqual(A.pacific_yesterday(before), D("2026-07-08"))
        self.assertEqual(A.pacific_yesterday(after), D("2026-07-09"))

    def test_same_instant_two_report_days(self):
        # a download at 02:00 UTC on Jan 10 is a Jan 10 Analytics day but a Jan 9 Sales day
        instant = dt.datetime(2026, 1, 10, 2, 0, tzinfo=dt.timezone.utc)
        self.assertEqual(A.utc_yesterday(instant + dt.timedelta(days=1)), D("2026-01-10"))
        self.assertEqual(A.pacific_yesterday(instant + dt.timedelta(days=1)), D("2026-01-09"))


class SalesTest(unittest.TestCase):
    def setUp(self):
        rows, self.days = A.load_sales(os.path.join(FIXTURES, "sales"))
        self.all_rows = rows
        self.rows = A.app_sales_rows(rows, APP)

    def test_days_include_empty_days(self):
        self.assertEqual(self.days, ["2026-01-05", "2026-01-06", "2026-01-07"])

    def test_filters_other_apps_and_keeps_in_app_purchases(self):
        self.assertEqual(len(self.all_rows), 8)
        self.assertEqual(len(self.rows), 7)
        self.assertNotIn("9876543210", {r["Apple Identifier"] for r in self.rows})
        self.assertIn("5555555555", {r["Apple Identifier"] for r in self.rows})   # IAP via Parent Identifier = SKU

    def test_product_types(self):
        kinds = A.sales_by_kind(self.rows)
        self.assertEqual(kinds["download"]["2026-01-05"], 7)    # 1 + 1F, other app excluded
        self.assertEqual(kinds["download"]["2026-01-06"], 2)    # 1T 3 and a refund of -1
        self.assertEqual(kinds["redownload"]["2026-01-05"], 1)
        self.assertEqual(kinds["update"]["2026-01-05"], 4)
        self.assertEqual(kinds["iap"]["2026-01-05"], 1)
        for pti, kind in [("1", "download"), ("1F", "download"), ("1T", "download"), ("F1", "download"),
                          ("3", "redownload"), ("3F", "redownload"), ("7T", "update"), ("IA1", "iap"),
                          ("IAY", "iap"), ("FI1", "iap"), ("", "other"), ("XYZ", "other")]:
            self.assertEqual(A.product_kind(pti), kind, pti)

    def test_breakdown_and_coverage(self):
        countries = A.sales_breakdown(self.rows, "Country Code", D("2026-01-05"), D("2026-01-06"))
        self.assertEqual(countries, {"US": 4, "FR": 2, "DE": 3})
        self.assertTrue(A.covered(self.days, D("2026-01-07"), 3))
        self.assertFalse(A.covered(self.days, D("2026-01-08"), 3))


class DownloadsDedupeTest(unittest.TestCase):
    def test_each_date_counted_once_latest_file_wins(self):
        by_day, revisions = analytics("downloads")
        self.assertEqual(revisions["2026-01-10"], 2)            # the date is in both files
        by_source = A.downloads_by_source(by_day)
        self.assertEqual(by_source["2026-01-09"], {"App Store search": 4, "App referrer": 2})
        self.assertEqual(by_source["2026-01-10"], {"App Store search": 3, "Web referrer": 1})   # not 6 + 2
        self.assertEqual(sum(A.total_series(by_source).values()), 17)

    def test_redownloads_other_apps_and_empty_counts_ignored(self):
        by_source = A.downloads_by_source(analytics("downloads")[0])
        self.assertEqual(by_source["2026-01-11"]["App Store search"], 5)   # other app's 9 filtered out
        self.assertEqual(by_source["2026-01-11"]["App referrer"], 0)        # empty cell


class RevisionTest(unittest.TestCase):
    def test_revised_date_uses_latest_file_only(self):
        sessions, revisions = analytics("sessions")
        installs, _ = analytics("installs")
        self.assertEqual(revisions["2026-01-01"], 2)
        daily = A.usage_daily(sessions, installs)
        self.assertEqual(daily["2026-01-01"]["sessions"], 17)    # not 6 (early file) and not 23 (sum)
        self.assertEqual(daily["2026-01-02"]["sessions"], 15)
        self.assertEqual(daily["2026-01-02"]["devices"], 12)     # empty "Unique Devices" with a session = 1
        self.assertEqual(daily["2026-01-02"]["installs"], 11)
        self.assertEqual(daily["2026-01-02"]["first_installs"], 10)
        self.assertEqual(daily["2026-01-03"]["deletes"], 2)

    def test_provisional_days_excluded_from_window(self):
        sessions, _ = analytics("sessions")
        installs, _ = analytics("installs")
        first, start, last, newest = A.usage_window(sessions, installs, provisional_days=2, cohort_days=30)
        self.assertEqual((first, start, last, newest), (D("2026-01-01"), D("2026-01-01"), D("2026-01-18"), D("2026-01-20")))
        self.assertEqual(A.usage_window(sessions, installs, 2, 7)[1], D("2026-01-12"))
        self.assertIsNone(A.usage_window({}, installs, 2, 30))


class RetentionTest(unittest.TestCase):
    def setUp(self):
        self.sessions, _ = analytics("sessions")
        self.installs, _ = analytics("installs")

    def test_cohorts_and_exact_day_retention(self):
        self.assertEqual(A.cohorts(self.installs), {D("2026-01-01"): 15, D("2026-01-02"): 10})  # empty UD -> Counts
        ret = A.retention(self.sessions, self.installs, D("2026-01-01"), D("2026-01-20"))
        self.assertEqual(ret, {1: (6, 25), 7: (1, 25), 14: (0, 25)})

    def test_only_complete_cohorts(self):
        ret = A.retention(self.sessions, self.installs, D("2026-01-01"), D("2026-01-07"), (1, 7))
        self.assertEqual(ret[7], (0, 0))           # no cohort is 7 days old yet
        self.assertEqual(ret[1], (6, 25))
        early = A.retention(self.sessions, self.installs, D("2026-01-01"), D("2026-01-01"), (1,))
        self.assertEqual(early[1], (0, 0))         # day after not in the data yet: no cohort counted

    def test_per_source(self):
        search = A.retention(self.sessions, self.installs, D("2026-01-01"), D("2026-01-20"), (1,), "App Store search")
        referrer = A.retention(self.sessions, self.installs, D("2026-01-01"), D("2026-01-20"), (1,), "App referrer")
        self.assertEqual(search[1], (5, 20))
        self.assertEqual(referrer[1], (1, 5))

    def test_deletions_within_seven_days(self):
        self.assertEqual(A.deleted_within(self.installs, D("2026-01-01"), D("2026-01-20")), (2, 25))
        self.assertEqual(A.deleted_within(self.installs, D("2026-01-01"), D("2026-01-20"), source="App referrer"), (0, 5))
        self.assertEqual(A.deleted_within(self.installs, D("2026-01-01"), D("2026-01-20"), within=14,
                                          source="App referrer"), (1, 5))   # deleted on day 11

    def test_first_day_minutes_and_share(self):
        minutes = A.first_day_minutes(self.sessions, D("2026-01-01"), D("2026-01-20"))
        self.assertEqual(len(minutes), 23)
        self.assertEqual(A.weighted_median(minutes), 2.5)
        s0, t0 = A.first_day_share(self.sessions, D("2026-01-01"), D("2026-01-20"))
        self.assertAlmostEqual(s0, 27 / 38)
        self.assertAlmostEqual(t0, 5400 / 6080)

    def test_coverage(self):
        daily = A.usage_daily(self.sessions, self.installs)
        got, dl, n = A.coverage(daily, {"2026-01-01": 45, "2026-01-02": 30}, D("2026-01-01"), D("2026-01-05"))
        self.assertEqual((got, dl, n), (25, 75, 2))


def fisher_reference(a, b, c, d):
    """Exact two-sided Fisher p-value with fractions (slow, only for tests)."""
    r1, r2, c1 = a + b, c + d, a + c
    n = r1 + r2

    def p(x):
        return Fraction(comb(r1, x) * comb(r2, c1 - x), comb(n, c1))
    observed = p(a)
    return float(sum(p(x) for x in range(max(0, c1 - r2), min(r1, c1) + 1) if p(x) <= observed))


class FisherTest(unittest.TestCase):
    def test_known_values(self):
        self.assertAlmostEqual(A.fisher_exact(3, 1, 1, 3), 34 / 70, places=9)        # lady tasting tea
        self.assertAlmostEqual(A.fisher_exact(1, 9, 11, 3), 0.0027594561852, places=9)  # textbook example
        self.assertEqual(A.fisher_exact(0, 0, 0, 0), 1.0)
        self.assertEqual(A.fisher_exact(5, 5, 0, 0), 1.0)

    def test_matches_exact_reference(self):
        for table in [(8, 2, 1, 5), (12, 38, 30, 20), (0, 20, 5, 15), (55, 134, 40, 60), (2, 3, 4, 50)]:
            self.assertAlmostEqual(A.fisher_exact(*table), fisher_reference(*table), places=9, msg=str(table))

    def test_symmetry(self):
        self.assertAlmostEqual(A.fisher_exact(12, 38, 30, 20), A.fisher_exact(30, 20, 12, 38), places=12)


class SourceTableTest(unittest.TestCase):
    def test_table_from_fixtures(self):
        by_source = A.downloads_by_source(analytics("downloads")[0])
        sessions, installs = analytics("sessions")[0], analytics("installs")[0]
        table = A.source_table(by_source, sessions, installs, D("2026-01-11"), D("2026-01-01"), D("2026-01-18"), 20)
        rows = {r["source"]: r for r in table["rows"]}
        self.assertEqual([r["source"] for r in table["rows"]][0], "App Store search")   # biggest first
        self.assertEqual(rows["App Store search"]["d7"], 12)
        self.assertEqual(rows["All sources"]["d30"], 17)
        self.assertEqual(rows["App Store search"]["return1"], (5, 20))
        self.assertEqual(rows["App referrer"]["return1"], (1, 5))
        self.assertEqual(rows["App Store search"]["deleted7"], (2, 20))
        self.assertEqual(rows["All sources"]["minutes"], (2.5, 23))
        self.assertEqual(table["tests"], [])    # the other sources have fewer than 20 devices: nothing to test

    def test_significance_with_bonferroni(self):
        rows = [{"source": "A", "return1": (30, 50), "deleted7": (5, 50)},
                {"source": "B", "return1": (10, 50), "deleted7": (5, 50)},
                {"source": "All sources", "return1": (40, 100), "deleted7": (10, 100)}]
        tests = A.compare_sources(rows, min_sample=20)
        self.assertEqual(len(tests), 4)
        self.assertAlmostEqual(tests[0]["threshold"], 0.05 / 4)
        by = {(t["metric"], t["source"]): t for t in tests}
        self.assertTrue(by[("return1", "A")]["significant"])
        self.assertFalse(by[("deleted7", "A")]["significant"])
        self.assertAlmostEqual(by[("deleted7", "B")]["p"], 1.0)


if __name__ == "__main__":
    unittest.main()
