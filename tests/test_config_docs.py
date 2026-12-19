"""Every setting the scripts read from the environment must be documented.

If this fails after you add an os.environ.get("NEW_SETTING") to a script, add NEW_SETTING to the
configuration table in README.md and as a commented-out example in docker-compose.yml.
"""
import glob
import os
import re
import unittest

ROOT = os.path.join(os.path.dirname(__file__), "..")


def read(*parts):
    with open(os.path.join(ROOT, *parts)) as f:
        return f.read()


def settings_used_by_the_scripts():
    names = set()
    for path in glob.glob(os.path.join(ROOT, "repo", "app", "*.py")) + glob.glob(os.path.join(ROOT, "weather", "app", "*.py")):
        with open(path) as f:
            names.update(re.findall(r"""os\.environ(?:\.get\(|\[)\s*["'](\w+)["']""", f.read()))
    return names


class ConfigurationIsDocumented(unittest.TestCase):
    def test_the_scripts_read_settings(self):
        used = settings_used_by_the_scripts()
        for expected in ("REPO", "INTERVAL_MIN", "MIN_FREE_GB", "PRUNE", "HEALTHCHECKS_URL"):
            self.assertIn(expected, used)

    def test_every_setting_is_in_the_readme_table(self):
        rows = [line for line in read("README.md").splitlines() if line.startswith("| `")]
        for name in sorted(settings_used_by_the_scripts()):
            self.assertTrue(any(f"`{name}`" in row.split("|")[1] for row in rows),
                            f"{name} is missing from the Configuration table in README.md")

    def test_every_setting_is_a_commented_example_in_the_compose_file(self):
        compose = read("docker-compose.yml")
        for name in sorted(settings_used_by_the_scripts()):
            self.assertRegex(compose, rf"(?m)^\s*#?\s*- {name}=",
                             f"{name} has no example line in docker-compose.yml")

    def test_the_compose_file_is_valid_with_every_example_switched_on(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML not installed")
        compose = read("docker-compose.yml")
        # switch on the commented-out examples: "#   - NAME=value" and the "# environment:" line
        compose = re.sub(r"(?m)^(\s*)#\s*(environment:)", r"\1\2", compose)
        compose = re.sub(r"(?m)^(\s*)#\s*(- [A-Z_]+=)", r"\1\2", compose)
        services = yaml.safe_load(compose)["services"]
        configured = {name.split("=")[0] for service in ("repo", "wx") for name in services[service]["environment"]}
        for name in settings_used_by_the_scripts():
            self.assertIn(name, configured)
        for service in services.values():
            for entry in service.get("environment", []):
                self.assertRegex(entry, r"^[A-Z_]+=")


if __name__ == "__main__":
    unittest.main()
