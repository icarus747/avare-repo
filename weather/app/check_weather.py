import json
import os
import sys
import time
import requests
from bs4 import BeautifulSoup

# Configuration (override with environment variables)
DEFAULT_REPO = "http://www.apps4av.org/regions/"
BASE_URL = (os.environ.get("REPO") or DEFAULT_REPO).rstrip("/") + "/"
CHECK_INTERVAL_SECONDS = int(os.environ.get("INTERVAL_MIN") or 60) * 60
REQUEST_TIMEOUT = (10, 30)  # (connect, read) seconds

# Optional Healthchecks.io style URL, pinged when an update starts, succeeds or fails
HEALTHCHECKS_URL = (os.environ.get("HEALTHCHECKS_URL") or "").strip()

# Paths
DOWNLOAD_DIR = "/config/www/regions"  # Directory for saving downloaded files
HEALTH_FILE = os.environ.get("HEALTH_FILE") or "/tmp/wx-health.json"  # read by the Docker HEALTHCHECK


def fetch_zip_files():
    """Scrapes the 'regions' directory for .zip files."""
    try:
        response = requests.get(BASE_URL)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, 'html.parser')
        zip_files = []
        
        for link in soup.find_all('a'):
            href = link.get('href')
            if href and href.endswith('.zip'):
                zip_files.append(BASE_URL + href)
        
        return zip_files
    except requests.RequestException as e:
        print(f"Error fetching zip files: {e}")
        return []

def download_file(url):
    """Downloads a file and saves it to the specified directory."""
    local_filename = os.path.join(DOWNLOAD_DIR, os.path.basename(url))
    
    try:
        with requests.get(url, stream=True) as response:
            response.raise_for_status()
            with open(local_filename, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
        print(f"Downloaded {local_filename}")
    except requests.RequestException as e:
        print(f"Error downloading {url}: {e}")

def ping(kind="", message=""):
    """Pings the Healthchecks.io style URL ('start', 'fail' or '' for success). Never raises."""
    if not HEALTHCHECKS_URL:
        return
    try:
        url = HEALTHCHECKS_URL.rstrip("/") + (f"/{kind}" if kind else "")
        requests.post(url, data=message.encode("utf-8")[:10000], timeout=10).raise_for_status()
    except Exception as e:  # noqa: BLE001 - monitoring must not break the updates
        print(f"Could not ping the Healthchecks URL ({kind or 'success'}): {e!r}")


def write_health(**fields):
    """Keeps the status file the Docker HEALTHCHECK reads (started / last_success, as unix times)."""
    try:
        try:
            with open(HEALTH_FILE) as f:
                status = json.load(f)
        except (OSError, ValueError):
            status = {}
        status.update(fields)
        with open(HEALTH_FILE + ".tmp", "w") as f:
            json.dump(status, f)
        os.replace(HEALTH_FILE + ".tmp", HEALTH_FILE)
    except OSError as e:
        print(f"Could not write the health status file: {e}")


def is_healthy(now=None):
    """Docker HEALTHCHECK: healthy while an update succeeded within three intervals (plus 10 minutes)."""
    now = now or time.time()
    try:
        with open(HEALTH_FILE) as f:
            status = json.load(f)
    except (OSError, ValueError):
        return False, "no status file: the weather updater has not started"
    last_good = max(status.get("last_success") or 0, status.get("started") or 0)
    limit = 3 * CHECK_INTERVAL_SECONDS + 600
    if now - last_good > limit:
        return False, f"no successful weather update for {(now - last_good) / 3600:.1f} hours"
    return True, "ok"


def check_for_updates():
    """Main logic for checking and downloading updated .zip files.

    Returns True if the listing was fetched and no download failed.
    """
    zip_files = fetch_zip_files()
    if not zip_files:
        return False

    counts = {"downloaded": 0, "unchanged": 0, "failed": 0}
    for file_url in zip_files:
        counts[download_file(file_url)] += 1

    print(
        f"Weather sync: {counts['downloaded']} updated, "
        f"{counts['unchanged']} unchanged, {counts['failed']} failed."
    )
    return counts["failed"] == 0


if __name__ == "__main__":
    if "--healthcheck" in sys.argv:
        healthy, reason = is_healthy()
        print(("healthy: " if healthy else "UNHEALTHY: ") + reason)
        sys.exit(0 if healthy else 1)

    os.makedirs(DOWNLOAD_DIR, exist_ok=True)
    write_health(started=time.time())
    while True:
        ping("start")
        try:
            ok = check_for_updates()
        except Exception as e:  # keep the loop alive whatever goes wrong
            print(f"Unexpected error: {e!r}")
            ok = False
        if ok:
            write_health(last_success=time.time())
        ping("" if ok else "fail", "weather update ok" if ok else "weather update failed, see the container log")
        time.sleep(CHECK_INTERVAL_SECONDS)
