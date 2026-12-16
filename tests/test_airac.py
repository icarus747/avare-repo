import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "repo", "app"))
import airac  # noqa: E402

# AIRAC effective dates, from the FAA AIP (GEN 0.1) and the ICAO schedule
CYCLES_2026 = [
    "2026-01-22", "2026-02-19", "2026-03-19", "2026-04-16", "2026-05-14", "2026-06-11", "2026-07-09",
    "2026-08-06", "2026-09-03", "2026-10-01", "2026-10-29", "2026-11-26", "2026-12-24",
]


class EffectiveDates(unittest.TestCase):
    def test_every_2026_cycle(self):
        for number, expected in enumerate(CYCLES_2026, start=1):
            self.assertEqual(airac.effective_date(f"26{number:02d}"), date.fromisoformat(expected))

    def test_the_versions_avare_publishes_right_now(self):
        self.assertEqual(airac.effective_date("2612"), date(2026, 11, 26))
        self.assertEqual(airac.effective_date("2613"), date(2026, 12, 24))
        self.assertEqual(airac.effective_date("2701"), date(2027, 1, 21))

    def test_first_and_last_cycles_of_neighbouring_years(self):
        self.assertEqual(airac.effective_date("2401"), date(2024, 1, 25))
        self.assertEqual(airac.effective_date("2413"), date(2024, 12, 26))
        self.assertEqual(airac.effective_date("2501"), date(2025, 1, 23))
        self.assertEqual(airac.effective_date("2513"), date(2025, 12, 25))
        self.assertEqual(airac.effective_date("2713"), date(2027, 12, 23))

    def test_not_a_cycle(self):
        for bad in ("2614", "2600", "261", "26130", "abcd", "", "9999"):
            with self.assertRaises(ValueError, msg=bad):
                airac.effective_date(bad)

    def test_describe(self):
        self.assertEqual(airac.describe("2612"), "valid 2026-11-26 until 2026-12-24")
        self.assertEqual(airac.describe("2613"), "valid 2026-12-24 until 2027-01-21")
        self.assertEqual(airac.describe("nope"), "")


class VersionForDate(unittest.TestCase):
    def test_cycle_boundaries(self):
        cases = {
            date(2026, 11, 25): "2611", date(2026, 11, 26): "2612", date(2026, 12, 14): "2612",
            date(2026, 12, 23): "2612", date(2026, 12, 24): "2613", date(2027, 1, 20): "2613",
            date(2027, 1, 21): "2701",  # the year rolls over: 2613 is followed by 2701
        }
        for day, expected in cases.items():
            self.assertEqual(airac.version_for(day), expected, day)

    def test_every_day_maps_to_the_cycle_that_contains_it(self):
        day = date(2024, 1, 1)
        while day < date(2030, 1, 1):
            start = airac.effective_date(airac.version_for(day))
            self.assertLessEqual(start, day)
            self.assertLess((day - start).days, airac.CYCLE_DAYS)
            day = date.fromordinal(day.toordinal() + 1)


class SelectVersions(unittest.TestCase):
    ALL = ["2611", "2612", "2613"]

    def test_today_is_mid_cycle_2612(self):
        # the situation on 2026-12-14: 2613 is published but not valid yet
        self.assertEqual(airac.select_versions(self.ALL, date(2026, 12, 14)), ("2612", "2613"))

    def test_day_before_and_day_of_the_change(self):
        self.assertEqual(airac.select_versions(self.ALL, date(2026, 12, 23)), ("2612", "2613"))
        self.assertEqual(airac.select_versions(self.ALL, date(2026, 12, 24)), ("2613", None))

    def test_prefetch_off(self):
        self.assertEqual(airac.select_versions(self.ALL, date(2026, 12, 14), prefetch=False), ("2612", None))

    def test_latest_policy_is_the_old_behavior(self):
        self.assertEqual(airac.select_versions(self.ALL, date(2026, 12, 14), policy="latest"), ("2613", None))

    def test_newest_cycle_not_published_yet(self):
        self.assertEqual(airac.select_versions(["2611", "2612"], date(2026, 12, 25)), ("2612", None))

    def test_only_future_folders(self):
        self.assertEqual(airac.select_versions(["2613"], date(2026, 12, 14)), ("2613", None))
        self.assertEqual(airac.select_versions(["2613", "2701"], date(2026, 12, 14)), ("2613", "2701"))

    def test_year_rollover(self):
        self.assertEqual(airac.select_versions(["2612", "2613", "2701"], date(2027, 1, 21)), ("2701", None))
        self.assertEqual(airac.select_versions(["2613", "2701"], date(2027, 1, 2)), ("2613", "2701"))

    def test_folders_that_are_not_cycles_are_ignored(self):
        self.assertEqual(airac.select_versions(["2612", "9999"], date(2026, 12, 14)), ("2612", None))
        self.assertEqual(airac.select_versions(["9998", "9999"], date(2026, 12, 14)), ("9999", None))

    def test_nothing(self):
        self.assertEqual(airac.select_versions([], date(2026, 12, 14)), (None, None))


class WakeUp(unittest.TestCase):
    def test_one_hour_before_the_change(self):
        # midnight at the start of 2026-12-24, plus the one minute margin
        self.assertEqual(airac.seconds_until_next_cycle(datetime(2026, 12, 23, 23, 0)), 3600 + 60)

    def test_just_after_the_change_waits_for_the_following_cycle(self):
        seconds = airac.seconds_until_next_cycle(datetime(2026, 12, 24, 0, 5))
        self.assertAlmostEqual(seconds / 86400, 28 - 5 / 1440 + 60 / 86400, places=4)


if __name__ == "__main__":
    unittest.main()
