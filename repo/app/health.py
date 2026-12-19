"""Health reporting for avare-repo.

The main loop (version_checker.py) keeps a small status file up to date. Docker runs this
file as the container's HEALTHCHECK (`python health.py`) and marks the container unhealthy
when the file says something is wrong:

  * the free disk space is below MIN_FREE_GB
  * a check has been running for more than HEALTH_STALL_HOURS (default 12)
  * the loop missed its scheduled check (it sleeps until next_check)
  * checks have been failing for more than HEALTH_FAIL_HOURS (default 3)

It can also ping a Healthchecks.io style URL (HEALTHCHECKS_URL) when a check starts,
succeeds or fails, so you get an alert when the container dies or stops reporting.
"""
import json
import os
import sys
import time

from housekeeping import format_size, free_bytes

STATUS_FILE = os.environ.get("HEALTH_FILE") or "/tmp/avare-health.json"
DOWNLOAD_DIR = "/config/www/regions"
GRACE_SECONDS = 15 * 60  # how late a scheduled check may be before the container is unhealthy


def write_status(status, path=None):
    """Writes the status file atomically, so the healthcheck never reads half of it."""
    path = path or STATUS_FILE
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(status, f)
    os.replace(tmp, path)


def read_status(path=None):
    """Returns the status dict, or None if the file is missing or unreadable."""
    try:
        with open(path or STATUS_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _hours(seconds):
    return f"{seconds / 3600:.1f} h"


def evaluate(status, now, free, min_free, stall_seconds=12 * 3600, fail_seconds=3 * 3600,
             grace_seconds=GRACE_SECONDS):
    """Decides whether the container is healthy. Returns (healthy, reason)."""
    if free is not None and free < min_free:
        return False, f"only {format_size(free)} free, below the {format_size(min_free)} minimum"
    if not status:
        return False, "no status file: the version checker has not started"

    state = status.get("state")
    since = status.get("since") or now
    if state in ("starting", "checking"):
        if now - since > stall_seconds:
            return False, f"a check has been running for {_hours(now - since)}"
    elif state == "sleeping":
        next_check = status.get("next_check")
        if next_check is not None and now > next_check + grace_seconds:
            return False, f"the scheduled check is {_hours(now - next_check)} late"
    else:
        return False, f"unknown state {state!r}"

    failing_since = status.get("failing_since")
    if failing_since is not None and now - failing_since > fail_seconds:
        detail = f": {status['message']}" if status.get("message") else ""
        return False, f"checks have been failing for {_hours(now - failing_since)}{detail}"

    return True, f"ok ({state}, version {status.get('version') or 'none yet'})"


def ping(base_url, kind="", message=""):
    """Pings a Healthchecks.io style URL: kind is 'start', 'fail' or '' (success).

    Never raises: a monitoring hiccup must not break the downloads.
    """
    base_url = (base_url or "").strip()
    if not base_url:
        return False
    url = base_url.rstrip("/") + (f"/{kind}" if kind else "")
    try:
        import requests
        requests.post(url, data=message.encode("utf-8")[:10000], timeout=10).raise_for_status()
        return True
    except Exception as e:  # noqa: BLE001 - see docstring
        print(f"Could not ping the Healthchecks URL ({kind or 'success'}): {e!r}")
        return False


def main():
    """Entry point for the Docker HEALTHCHECK: exit code 0 = healthy, 1 = unhealthy."""
    min_free = int(float(os.environ.get("MIN_FREE_GB") or 10) * 1024 ** 3)
    healthy, reason = evaluate(
        read_status(),
        time.time(),
        free_bytes(DOWNLOAD_DIR),
        min_free,
        stall_seconds=float(os.environ.get("HEALTH_STALL_HOURS") or 12) * 3600,
        fail_seconds=float(os.environ.get("HEALTH_FAIL_HOURS") or 3) * 3600,
    )
    print(("healthy: " if healthy else "UNHEALTHY: ") + reason)
    return 0 if healthy else 1


if __name__ == "__main__":
    sys.exit(main())
