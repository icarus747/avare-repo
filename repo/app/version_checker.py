import os
import re
import shutil
import subprocess
import time
import subprocess
import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from airac import describe, seconds_until_next_cycle, select_versions
import health
from housekeeping import dir_size, format_size, free_bytes, has_room, plan_prune

# Configuration (override with environment variables)
DEFAULT_REPO = "http://www.apps4av.org/regions/"
BASE_URL = (os.environ.get("REPO") or DEFAULT_REPO).rstrip("/") + "/"
CHECK_INTERVAL_HOURS = float(os.environ.get("CHECK_INTERVAL_HOURS") or 24)
RETRY_MINUTES = float(os.environ.get("RETRY_MINUTES") or 30)
# "valid": version.php holds the cycle that is valid today. "latest": the highest number on the server
VERSION_POLICY = (os.environ.get("VERSION_POLICY") or "valid").lower()
# Download the next cycle ahead of time so it is ready the moment it becomes valid
PREFETCH_NEXT = (os.environ.get("PREFETCH_NEXT") or "true").lower() in ("1", "true", "yes", "on")
# Free space (in GB) that must be left over after a download. A download that would eat into it is refused
MIN_FREE_GB = float(os.environ.get("MIN_FREE_GB") or 10)
MIN_FREE_BYTES = int(MIN_FREE_GB * 1024 ** 3)
# Delete chart cycles that have expired, once the cycle that replaced them is in place
PRUNE = (os.environ.get("PRUNE") or "true").lower() in ("1", "true", "yes", "on")
# How many expired cycles to keep as a safety net (0 = delete every expired cycle)
PRUNE_KEEP_PREVIOUS = int(os.environ.get("PRUNE_KEEP_PREVIOUS") or 0)
# Only log what would be deleted
PRUNE_DRY_RUN = (os.environ.get("PRUNE_DRY_RUN") or "false").lower() in ("1", "true", "yes", "on")
# Optional Healthchecks.io style URL, pinged when a check starts, succeeds or fails
HEALTHCHECKS_URL = (os.environ.get("HEALTHCHECKS_URL") or "").strip()
REQUEST_TIMEOUT = (10, 30)  # (connect, read) seconds
MTIME_SLACK_SECONDS = 2  # tolerance when comparing local and remote timestamps

# Constants
VERSION_URL = "http://www.apps4av.org/regions/version.php"
BASE_URL = URL(os.environ["REPO"])
CHECK_INTERVAL_DAYS = 30
VERSION_FILE = "/config/www/regions/version.php"  # Local version file
STATIC_PATH = "/config/www/regions/static"
INPUT_FILE = "input.txt"
DOWNLOAD_DIR = "/config/www/regions"  # Directory for downloading files

# One shared session: connection reuse for the many small HEAD requests, plus
# automatic retries for transient server errors
SESSION = requests.Session()
_retry = Retry(total=3, backoff_factor=0.5, status_forcelist=(500, 502, 503, 504))
SESSION.mount("http://", HTTPAdapter(max_retries=_retry))
SESSION.mount("https://", HTTPAdapter(max_retries=_retry))


# What the Docker healthcheck and the Healthchecks.io ping report (see health.py)
HEALTH = {"state": "starting", "since": time.time(), "next_check": None, "last_ok": None,
          "failing_since": None, "version": None, "message": ""}
PROBLEMS = []  # what went wrong during the current check, in plain words


def save_health():
    try:
        health.write_status(HEALTH)
    except OSError as e:  # reporting must never stop the downloads
        print(f"Could not write the health status file: {e}")


def begin_check():
    PROBLEMS.clear()
    HEALTH.update(state="checking", since=time.time(), next_check=None)
    save_health()
    health.ping(HEALTHCHECKS_URL, "start")


def finish_check(ok, delay):
    """Records the result of a check and when the next one is due."""
    now = time.time()
    HEALTH.update(state="sleeping", since=now, next_check=now + delay, last_ok=ok,
                  version=get_local_version(), message="; ".join(PROBLEMS))
    if ok:
        HEALTH["failing_since"] = None
    elif HEALTH["failing_since"] is None:
        HEALTH["failing_since"] = now
    save_health()

    summary = f"version.php {HEALTH['version'] or 'not set'}; {format_size(free_bytes(DOWNLOAD_DIR))} free"
    if PROBLEMS:
        summary = "; ".join(PROBLEMS) + "\n" + summary
    health.ping(HEALTHCHECKS_URL, "" if ok else "fail", summary)


def get_remote_versions():
    """Scrapes the base URL's directory listing and returns the numeric folder names, lowest first.

def get_remote_version():
    """Scrapes the base URL's directory listing and returns the highest numeric folder name."""
    try:
        response = requests.get(str(BASE_URL))
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        versions = []
        for link in soup.find_all("a"):
            href = link.get("href", "")
            # Take the last path segment so "2411/", "/regions/2411/" and full URLs all work
            name = href.rstrip("/").split("/")[-1]
            if re.fullmatch(r"\d+", name):
                versions.append(name)

        if not versions:
            print("No numeric version folders found at remote.")
            return None

        return max(versions, key=int)  # compare numerically, return the original folder name
    except requests.RequestException as e:
        print(f"Error fetching remote version: {e}")
        return None


def get_local_version():
    """Reads the locally stored version number, or None if missing/invalid."""
    if os.path.exists(VERSION_FILE):
        with open(VERSION_FILE, "r") as f:
            value = f.read().strip()
        if value.isdigit():
            return value
    return None


def get_local_static():
    if len(glob(f"{STATIC_PATH}/*.zip")) >= 117:
        return True
    return False


def save_local_version(version):
    """Writes the downloaded version number to the local version.php file."""
    os.makedirs(os.path.dirname(VERSION_FILE), exist_ok=True)
    with open(VERSION_FILE, "w") as f:
        f.write(version)
    print(f"Local version file {VERSION_FILE} set to {version}")


def fetch_files_from_directory(version):
    """Scrapes zip and txt files from the specified version directory."""
    dir_url = f"{BASE_URL}{version}/"
    try:
        response = requests.get(dir_url)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        files = []

        for link in soup.find_all("a"):
            href = link.get("href")
            if href and (href.endswith(".zip") or href.endswith(".txt")):
                full_path = dir_url + href
                files.append(full_path)

        return files
    except requests.RequestException as e:
        print(f"Error fetching files from directory: {e}")
        return []


def save_to_input_file(files):
    """Saves the list of file URLs to input.txt."""
    with open(INPUT_FILE, "w") as f:
        for file_url in files:
            f.write(file_url + "\n")


def download_files_with_aria2(version):
    """Calls aria2c to download the files listed in input.txt. Returns True on success."""
    download_path = os.path.join(DOWNLOAD_DIR, version)
    os.makedirs(download_path, exist_ok=True)

    try:
        with zipfile.ZipFile(path) as z:
            stamp = z.read("databases").decode().split()[0]
    except (OSError, KeyError, IndexError, UnicodeDecodeError, zipfile.BadZipFile) as e:
        print(f"{version}: could not read the version stamp in databases.zip ({e!r})")
        return
    if stamp != version:
        print(f"WARNING: {version}/databases.zip is stamped {stamp}, not {version}")


def bytes_needed(urls, dest_dir):
    """Asks the server how big the files are. Returns (bytes still to download, files of unknown size).

    A leftover .part file counts as already downloaded, since aria2 resumes it. A changed
    file keeps its old copy until the new one is whole, so it counts in full.
    """
    needed = unknown = 0
    for url in urls:
        info = get_remote_info(url)
        if info is None or info[0] is None:
            unknown += 1
            continue
        part = local_path(dest_dir, url) + ".part"
        have = os.path.getsize(part) if os.path.exists(part) else 0
        needed += max(info[0] - have, 0)
    return needed, unknown


def make_room(name, needed, unknown=0):
    """Makes sure `needed` bytes fit with MIN_FREE_GB to spare, pruning expired cycles if that helps.

    Returns False (and says why) if they don't fit, so the download is skipped instead of
    filling the disk. Whatever is already downloaded and served stays untouched.
    """
    free = free_bytes(DOWNLOAD_DIR)
    if has_room(free, needed, MIN_FREE_BYTES):
        return True

    print(f"{name}: needs {format_size(needed)} but only {format_size(free)} is free "
          f"(keeping {MIN_FREE_GB:g} GB spare).")
    if PRUNE and prune_old_versions():
        free = free_bytes(DOWNLOAD_DIR)
        if has_room(free, needed, MIN_FREE_BYTES):
            print(f"{name}: enough room after deleting expired cycles ({format_size(free)} free).")
            return True

    print(f"NOT ENOUGH DISK SPACE for {name}: {format_size(needed)} to download, {format_size(free)} free, "
          f"{MIN_FREE_GB:g} GB must stay free. Download skipped; free up space or lower MIN_FREE_GB."
          + (f" ({unknown} files of unknown size are not counted.)" if unknown else ""))
    PROBLEMS.append(f"not enough disk space for {name}")
    return False


def sync_directory(name):
    """Brings the local copy of the remote directory <name> up to date.

    Only files that are missing or that changed on the server are downloaded.
    Returns True if the local copy is complete afterwards.
    """
    files = fetch_files_from_directory(name)
    if files is None:
        return False
    if not files:
        print(f"No files found in {name}.")
        return False


    print(
        f"{name}: {len(files)} files: {counts['current']} up to date, "
        f"{counts['new']} new, {counts['changed']} changed"
        + (f", {counts['unchecked']} could not be checked" if counts["unchecked"] else "")
        + "."
    )
    if not to_download:
        return True
    needed, unknown = bytes_needed(to_download, dest_dir)
    if not make_room(name, needed, unknown):
        return False
    print(f"{name}: downloading {format_size(needed)}; {format_size(free_bytes(DOWNLOAD_DIR))} free before the download.")
    return download_files_with_aria2(to_download, dest_dir)


def prune_old_versions():
    """Deletes chart cycle folders older than the cycle version.php points at.

    version.php is the reference, not the cycle that should be current: if a download
    failed and version.php is still on an older cycle, that cycle (and anything newer)
    is kept. Only folders named like a cycle (YYNN) are ever touched. Returns the
    names that were deleted (or would be, in a dry run).
    """
    if not PRUNE or not os.path.isdir(DOWNLOAD_DIR):
        return []
    served = get_local_version()
    if served is None:
        return []

    folders = [
        name for name in os.listdir(DOWNLOAD_DIR)
        if re.fullmatch(r"\d{4}", name)
        and os.path.isdir(os.path.join(DOWNLOAD_DIR, name))
        and not os.path.islink(os.path.join(DOWNLOAD_DIR, name))
    ]
    pruned = []
    for name in plan_prune(folders, served, PRUNE_KEEP_PREVIOUS):
        path = os.path.join(DOWNLOAD_DIR, name)
        size = format_size(dir_size(path))
        if PRUNE_DRY_RUN:
            print(f"Dry run: would delete expired cycle {name} ({describe(name)}), freeing {size}.")
        else:
            try:
                shutil.rmtree(path)
            except OSError as e:
                print(f"Could not delete expired cycle {name}: {e}")
                continue
            print(f"Deleted expired cycle {name} ({describe(name)}), freed {size}; version.php is {served}.")
        pruned.append(name)
    return pruned


def publish_version(version):
    """Makes sure <version> is fully downloaded and up to date, then points version.php at it.

    local_version = get_local_version()
    if VERSION_POLICY == "latest" and local_version is not None and int(version) < int(local_version):
        print("Local version is up-to-date.")
        return True

    if local_version != version:
        detail = describe(version)
        print(f"Version {version} is current" + (f" ({detail})" if detail else "")
              + f"; version.php says {local_version or 'nothing'}.")

    if not sync_directory(version):
        print(f"Version {version} is not fully downloaded yet; version.php stays at {local_version}.")
        PROBLEMS.append(f"{version} is not fully downloaded")
        return False

    check_database_stamp(version)
    if local_version != version:
        save_local_version(version)
    return True


def check_for_updates(today=None):
    """Brings version.php and the chart folders up to date. Returns False if a retry is needed."""
    today = today or date.today()
    print(f"Disk: {format_size(free_bytes(DOWNLOAD_DIR))} free (warning below {MIN_FREE_GB:g} GB).")
    remote_versions = get_remote_versions()
    if not remote_versions:
        PROBLEMS.append("could not read the version list from the server")
        return False

    if local_version is None or int(remote_version) > int(local_version):
        print(f"New version found: {remote_version} (local: {local_version})")
        files = fetch_files_from_directory(remote_version)
        if files:
            save_to_input_file(files)
            if download_files_with_aria2(remote_version):
                save_local_version(remote_version)
                print(f"Updated input.txt with {len(files)} files and downloaded them.")
            else:
                print("Download failed; will retry next check.")
        else:
            print(f"{upcoming} is not complete; it will be tried again at the next check.")

    prune_old_versions()
    return ok


def check_for_static():
    """Makes sure the static files are present and current. Returns False if a retry is needed."""
    return sync_directory("static")


def format_delay(seconds):
    return f"{seconds / 3600:.1f} hours" if seconds >= 5400 else f"{seconds / 60:.0f} minutes"


def main():
    print(f"****Using {BASE_URL} as source.****")
    print(f"Version policy: {VERSION_POLICY}; download the next cycle early: {PREFETCH_NEXT}")
    print(f"Keep at least {MIN_FREE_GB:g} GB free; downloads that would eat into it are refused.")
    print("Healthchecks.io pings: " + ("on" if HEALTHCHECKS_URL else "off (set HEALTHCHECKS_URL to enable)"))
    print(f"Delete expired cycles: {PRUNE}" + (f" (keeping {PRUNE_KEEP_PREVIOUS} older)" if PRUNE and PRUNE_KEEP_PREVIOUS else "")
          + (" [dry run]" if PRUNE and PRUNE_DRY_RUN else ""))
    save_health()
    while True:
        begin_check()
        try:
            ok = check_for_updates()
            ok = check_for_static() and ok  # always run both checks
        except Exception as e:  # keep the loop alive whatever goes wrong
            print(f"Unexpected error: {e!r}")
            PROBLEMS.append(f"unexpected error: {e!r}")
            ok = False

        delay = CHECK_INTERVAL_HOURS * 3600 if ok else RETRY_MINUTES * 60
        reason = ""
        if VERSION_POLICY == "valid":
            # Wake up just after midnight when the next cycle becomes valid, so version.php switches on time
            until_next_cycle = seconds_until_next_cycle(datetime.now())
            if until_next_cycle < delay:
                delay, reason = until_next_cycle, " (a new cycle becomes valid then)"
        delay = max(delay, 60)
        finish_check(ok, delay)
        print(("Next check in " if ok else "Retrying in ") + format_delay(delay) + reason + ".")
        time.sleep(delay)


if __name__ == "__main__":
    print(f'****Using {BASE_URL} as source.****')
    while True:
        check_for_updates()
        check_for_static()
        time.sleep(CHECK_INTERVAL_DAYS * 24 * 60 * 60)
