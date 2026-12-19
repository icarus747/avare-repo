import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "repo", "app"))
import health  # noqa: E402

try:
    import requests  # noqa: E402
    import version_checker  # noqa: E402
except ImportError:
    requests = version_checker = None

GB = 1024 ** 3
NOW = 1_800_000_000


def status(**fields):
    base = {"state": "sleeping", "since": NOW - 60, "next_check": NOW + 3600, "last_ok": True,
            "failing_since": None, "version": "2612", "message": ""}
    base.update(fields)
    return base


class Evaluate(unittest.TestCase):
    def check(self, st, free=50 * GB, **kw):
        return health.evaluate(st, NOW, free, 10 * GB, **kw)

    def test_a_sleeping_loop_is_healthy(self):
        healthy, reason = self.check(status())
        self.assertTrue(healthy, reason)
        self.assertIn("2612", reason)

    def test_low_disk_space(self):
        healthy, reason = self.check(status(), free=5 * GB)
        self.assertFalse(healthy)
        self.assertIn("free", reason)

    def test_no_status_file(self):
        self.assertFalse(self.check(None)[0])

    def test_a_long_download_is_fine_but_a_stuck_one_is_not(self):
        self.assertTrue(self.check(status(state="checking", since=NOW - 3 * 3600, next_check=None))[0])
        healthy, reason = self.check(status(state="checking", since=NOW - 13 * 3600, next_check=None))
        self.assertFalse(healthy)
        self.assertIn("running for", reason)
        self.assertFalse(self.check(status(state="starting", since=NOW - 13 * 3600))[0])

    def test_a_missed_check(self):
        self.assertTrue(self.check(status(next_check=NOW - 600))[0])  # inside the grace period
        healthy, reason = self.check(status(next_check=NOW - 2 * 3600))
        self.assertFalse(healthy)
        self.assertIn("late", reason)

    def test_failing_for_too_long(self):
        self.assertTrue(self.check(status(last_ok=False, failing_since=NOW - 3600))[0])
        healthy, reason = self.check(status(last_ok=False, failing_since=NOW - 4 * 3600,
                                            message="not enough disk space for 2613"))
        self.assertFalse(healthy)
        self.assertIn("not enough disk space for 2613", reason)

    def test_thresholds_can_be_changed(self):
        st = status(last_ok=False, failing_since=NOW - 3600)
        self.assertFalse(self.check(st, fail_seconds=1800)[0])

    def test_unknown_state(self):
        self.assertFalse(self.check(status(state="???"))[0])


class StatusFile(unittest.TestCase):
    def test_round_trip_and_missing_or_broken_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "health.json")
            self.assertIsNone(health.read_status(path))
            health.write_status({"state": "sleeping", "version": "2612"}, path)
            self.assertEqual(health.read_status(path), {"state": "sleeping", "version": "2612"})
            self.assertEqual(os.listdir(tmp), ["health.json"])  # no temp file left behind
            with open(path, "w") as f:
                f.write("{not json")
            self.assertIsNone(health.read_status(path))


@unittest.skipIf(requests is None, "requests / beautifulsoup4 not installed")
class Ping(unittest.TestCase):
    def test_urls(self):
        with mock.patch("requests.post") as post:
            self.assertTrue(health.ping("https://hc-ping.com/abc/", "start"))
            self.assertTrue(health.ping("https://hc-ping.com/abc", "", "all good"))
            self.assertTrue(health.ping("https://hc-ping.com/abc", "fail", "oops"))
        urls = [call.args[0] for call in post.call_args_list]
        self.assertEqual(urls, ["https://hc-ping.com/abc/start", "https://hc-ping.com/abc", "https://hc-ping.com/abc/fail"])
        self.assertEqual(post.call_args_list[2].kwargs["data"], b"oops")

    def test_no_url_means_no_request(self):
        with mock.patch("requests.post") as post:
            self.assertFalse(health.ping("", "start"))
            self.assertFalse(health.ping(None))
        post.assert_not_called()

    def test_a_broken_monitor_never_raises(self):
        with mock.patch("requests.post", side_effect=requests.ConnectionError("down")):
            with redirect_stdout(io.StringIO()) as out:
                self.assertFalse(health.ping("https://hc-ping.com/abc", "fail"))
        self.assertIn("Could not ping", out.getvalue())


@unittest.skipIf(version_checker is None, "requests / beautifulsoup4 not installed")
class CheckLifecycle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = {n: getattr(version_checker, n) for n in ("DOWNLOAD_DIR", "VERSION_FILE", "HEALTHCHECKS_URL")}
        version_checker.DOWNLOAD_DIR = self.tmp.name
        version_checker.VERSION_FILE = os.path.join(self.tmp.name, "version.php")
        version_checker.HEALTHCHECKS_URL = "https://hc-ping.com/abc"
        self.saved_file = health.STATUS_FILE
        health.STATUS_FILE = os.path.join(self.tmp.name, "health.json")
        version_checker.HEALTH.update(state="starting", failing_since=None, last_ok=None)

    def tearDown(self):
        for n, v in self.saved.items():
            setattr(version_checker, n, v)
        health.STATUS_FILE = self.saved_file
        self.tmp.cleanup()

    def test_success_then_failure_then_recovery(self):
        v = version_checker
        with mock.patch("health.ping") as ping, redirect_stdout(io.StringIO()):
            v.begin_check()
            self.assertEqual(health.read_status()["state"], "checking")
            v.finish_check(True, 3600)
            st = health.read_status()
            self.assertEqual((st["state"], st["last_ok"], st["failing_since"]), ("sleeping", True, None))
            self.assertAlmostEqual(st["next_check"] - st["since"], 3600, delta=1)

            v.begin_check()
            v.PROBLEMS.append("not enough disk space for 2613")
            v.finish_check(False, 1800)
            first_failure = health.read_status()["failing_since"]
            self.assertIsNotNone(first_failure)
            self.assertIn("not enough disk space", health.read_status()["message"])

            v.begin_check()
            v.finish_check(False, 1800)  # still failing: the clock keeps the first failure time
            self.assertEqual(health.read_status()["failing_since"], first_failure)

            v.begin_check()
            v.finish_check(True, 3600)
            self.assertIsNone(health.read_status()["failing_since"])

        kinds = [call.args[1] for call in ping.call_args_list]
        self.assertEqual(kinds, ["start", "", "start", "fail", "start", "fail", "start", ""])
        self.assertIn("not enough disk space for 2613", ping.call_args_list[3].args[2])

    def test_an_unwritable_status_file_does_not_stop_the_loop(self):
        health.STATUS_FILE = os.path.join(self.tmp.name, "no", "such", "dir", "health.json")
        with mock.patch("health.ping"), redirect_stdout(io.StringIO()) as out:
            version_checker.begin_check()
            version_checker.finish_check(True, 60)
        self.assertIn("Could not write the health status file", out.getvalue())


@unittest.skipIf(requests is None, "requests / beautifulsoup4 not installed")
class WeatherHealth(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, os.path.join(HERE, "..", "weather", "app"))
        import check_weather
        self.wx = check_weather
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (self.wx.HEALTH_FILE, self.wx.CHECK_INTERVAL_SECONDS)
        self.wx.HEALTH_FILE = os.path.join(self.tmp.name, "wx.json")
        self.wx.CHECK_INTERVAL_SECONDS = 3600

    def tearDown(self):
        self.wx.HEALTH_FILE, self.wx.CHECK_INTERVAL_SECONDS = self.saved
        self.tmp.cleanup()

    def test_healthy_until_three_intervals_pass_without_a_success(self):
        self.assertFalse(self.wx.is_healthy(NOW)[0])  # nothing written yet
        self.wx.write_health(started=NOW)
        self.assertTrue(self.wx.is_healthy(NOW + 3600)[0])
        self.assertFalse(self.wx.is_healthy(NOW + 4 * 3600)[0])
        self.wx.write_health(last_success=NOW + 3 * 3600)
        self.assertTrue(self.wx.is_healthy(NOW + 4 * 3600)[0])
        self.assertTrue(self.wx.is_healthy(NOW + 6 * 3600)[0])
        self.assertFalse(self.wx.is_healthy(NOW + 8 * 3600)[0])

    def test_check_for_updates_reports_success_and_failure(self):
        with mock.patch.object(self.wx, "fetch_zip_files", return_value=None), redirect_stdout(io.StringIO()):
            self.assertFalse(self.wx.check_for_updates())
        with mock.patch.object(self.wx, "fetch_zip_files", return_value=["http://s/a.zip", "http://s/b.zip"]), \
                mock.patch.object(self.wx, "download_file", side_effect=["downloaded", "unchanged"]), \
                redirect_stdout(io.StringIO()):
            self.assertTrue(self.wx.check_for_updates())
        with mock.patch.object(self.wx, "fetch_zip_files", return_value=["http://s/a.zip", "http://s/b.zip"]), \
                mock.patch.object(self.wx, "download_file", side_effect=["downloaded", "failed"]), \
                redirect_stdout(io.StringIO()):
            self.assertFalse(self.wx.check_for_updates())


if __name__ == "__main__":
    unittest.main()
