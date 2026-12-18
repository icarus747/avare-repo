import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "repo", "app"))
import housekeeping  # noqa: E402

try:
    import version_checker  # noqa: E402  (needs requests and beautifulsoup4)
except ImportError:
    version_checker = None


class PlanPrune(unittest.TestCase):
    def test_expired_cycles_go_and_the_served_and_newer_ones_stay(self):
        folders = ["2610", "2611", "2612", "2613"]
        self.assertEqual(housekeeping.plan_prune(folders, "2612"), ["2610", "2611"])
        self.assertEqual(housekeeping.plan_prune(folders, "2613"), ["2610", "2611", "2612"])
        self.assertEqual(housekeeping.plan_prune(folders, "2610"), [])

    def test_keep_previous(self):
        folders = ["2610", "2611", "2612", "2613"]
        self.assertEqual(housekeeping.plan_prune(folders, "2613", keep_previous=1), ["2610", "2611"])
        self.assertEqual(housekeeping.plan_prune(folders, "2613", keep_previous=3), [])
        self.assertEqual(housekeeping.plan_prune(folders, "2613", keep_previous=99), [])
        self.assertEqual(housekeeping.plan_prune(folders, "2613", keep_previous=-5), ["2610", "2611", "2612"])

    def test_year_rollover_sorts_by_date_not_by_number(self):
        # 2701 is newer than 2613 even though 2613 is the bigger number
        self.assertEqual(housekeeping.plan_prune(["2612", "2613", "2701"], "2701"), ["2612", "2613"])
        self.assertEqual(housekeeping.plan_prune(["2612", "2613", "2701"], "2613"), ["2612"])

    def test_things_that_are_not_cycles_are_never_touched(self):
        self.assertEqual(housekeeping.plan_prune(["static", "9999", "weather", "2611", "2612"], "2612"), ["2611"])

    def test_if_the_served_version_is_unknown_nothing_is_deleted(self):
        for served in (None, "", "abcd", "9999", "2614"):
            self.assertEqual(housekeeping.plan_prune(["2611", "2612"], served), [], served)


class FormatSize(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(housekeeping.format_size(0), "0 B")
        self.assertEqual(housekeeping.format_size(1536), "1.5 KB")
        self.assertEqual(housekeeping.format_size(3 * 1024 ** 3), "3.0 GB")
        self.assertEqual(housekeeping.format_size(3000 * 1024 ** 3), "3000.0 GB")


@unittest.skipIf(version_checker is None, "requests / beautifulsoup4 not installed")
class PruneOldVersions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.saved = {name: getattr(version_checker, name) for name in
                      ("DOWNLOAD_DIR", "VERSION_FILE", "PRUNE", "PRUNE_KEEP_PREVIOUS", "PRUNE_DRY_RUN")}
        version_checker.DOWNLOAD_DIR = self.dir
        version_checker.VERSION_FILE = os.path.join(self.dir, "version.php")
        version_checker.PRUNE, version_checker.PRUNE_KEEP_PREVIOUS, version_checker.PRUNE_DRY_RUN = True, 0, False
        for name in ("2611", "2612", "2613", "static"):
            os.makedirs(os.path.join(self.dir, name))
            with open(os.path.join(self.dir, name, "file.zip"), "wb") as f:
                f.write(b"x" * 1000)
        with open(os.path.join(self.dir, "weather.zip"), "wb") as f:
            f.write(b"weather")

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(version_checker, name, value)
        self.tmp.cleanup()

    def serve(self, version):
        with open(version_checker.VERSION_FILE, "w") as f:
            f.write(version)

    def left(self):
        return sorted(os.listdir(self.dir))

    def run_prune(self):
        with redirect_stdout(io.StringIO()):
            return version_checker.prune_old_versions()

    def test_deletes_only_expired_cycle_folders(self):
        self.serve("2612")
        self.assertEqual(self.run_prune(), ["2611"])
        self.assertEqual(self.left(), ["2612", "2613", "static", "version.php", "weather.zip"])

    def test_a_failed_switch_keeps_the_cycle_still_being_served(self):
        self.serve("2611")  # 2612 never finished downloading, so version.php is still on 2611
        self.assertEqual(self.run_prune(), [])
        self.assertEqual(self.left(), ["2611", "2612", "2613", "static", "version.php", "weather.zip"])

    def test_nothing_is_deleted_without_a_version_file(self):
        self.assertEqual(self.run_prune(), [])
        self.assertEqual(len(self.left()), 5)

    def test_dry_run_and_switch_off(self):
        self.serve("2613")
        version_checker.PRUNE_DRY_RUN = True
        self.assertEqual(self.run_prune(), ["2611", "2612"])
        self.assertEqual(len(self.left()), 6)
        version_checker.PRUNE_DRY_RUN, version_checker.PRUNE = False, False
        self.assertEqual(self.run_prune(), [])
        self.assertEqual(len(self.left()), 6)

    def test_keep_previous(self):
        self.serve("2613")
        version_checker.PRUNE_KEEP_PREVIOUS = 1
        self.assertEqual(self.run_prune(), ["2611"])
        self.assertEqual(self.left(), ["2612", "2613", "static", "version.php", "weather.zip"])

    def test_a_symlinked_folder_is_not_followed(self):
        self.serve("2613")
        outside = tempfile.mkdtemp()
        try:
            os.symlink(outside, os.path.join(self.dir, "2610"))
            self.run_prune()
            self.assertTrue(os.path.isdir(outside))
            self.assertTrue(os.path.islink(os.path.join(self.dir, "2610")))
        finally:
            os.rmdir(outside)


if __name__ == "__main__":
    unittest.main()
