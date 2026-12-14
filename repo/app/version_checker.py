import os
import re
import subprocess
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

# Configuration (override with environment variables)
DEFAULT_REPO = "http://www.apps4av.org/regions/"
BASE_URL = (os.environ.get("REPO") or DEFAULT_REPO).rstrip("/") + "/"
CHECK_INTERVAL_HOURS = float(os.environ.get("CHECK_INTERVAL_HOURS") or 24)
RETRY_MINUTES = float(os.environ.get("RETRY_MINUTES") or 30)
REQUEST_TIMEOUT = (10, 30)  # (connect, read) seconds

# Paths
DOWNLOAD_DIR = "/config/www/regions"  # Directory for downloading files
VERSION_FILE = f"{DOWNLOAD_DIR}/version.php"  # Local version file
INPUT_FILE = "input.txt"


def get_remote_version():
    """Scrapes the base URL's directory listing and returns the highest numeric folder name."""
    try:
        response = requests.get(BASE_URL, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"Error fetching remote version: {e}")
        return None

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


def get_local_version():
    """Reads the locally stored version number, or None if missing/invalid."""
    if os.path.exists(VERSION_FILE):
        with open(VERSION_FILE, "r") as f:
            value = f.read().strip()
        if value.isdigit():
            return value
    return None


def save_local_version(version):
    """Writes the downloaded version number to the local version.php file."""
    os.makedirs(os.path.dirname(VERSION_FILE), exist_ok=True)
    with open(VERSION_FILE, "w") as f:
        f.write(version)
    print(f"Local version file {VERSION_FILE} set to {version}")


def fetch_files_from_directory(name):
    """Scrapes zip and txt file URLs from the remote directory <name>.

    Returns a list of URLs (possibly empty), or None if the listing could not be fetched.
    """
    dir_url = f"{BASE_URL}{name}/"
    try:
        response = requests.get(dir_url, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
    except requests.RequestException as e:
        print(f"Error fetching files from {dir_url}: {e}")
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    files = []
    for link in soup.find_all("a"):
        href = link.get("href")
        if href and href.endswith((".zip", ".txt")):
            files.append(urljoin(dir_url, href))
    return files


def needs_download(dest_dir, url):
    """True if the file is missing, or only partly downloaded (aria2 leaves a .aria2 control file)."""
    path = os.path.join(dest_dir, os.path.basename(urlparse(url).path))
    return not os.path.exists(path) or os.path.exists(path + ".aria2")


def download_files_with_aria2(urls, dest_dir):
    """Calls aria2c to download the given URLs into dest_dir. Returns True on success."""
    with open(INPUT_FILE, "w") as f:
        for url in urls:
            f.write(url + "\n")

    try:
        subprocess.run(
            ["aria2c", "-i", INPUT_FILE, "-d", dest_dir, "--continue=true"],
            check=True,
        )
        print(f"Downloaded files to {dest_dir}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error running aria2c: {e}")
        return False


def sync_directory(name):
    """Downloads any files from the remote directory <name> that are missing or incomplete locally.

    Returns True if the local copy is complete afterwards.
    """
    files = fetch_files_from_directory(name)
    if files is None:
        return False
    if not files:
        print(f"No files found in {name}.")
        return False

    dest_dir = os.path.join(DOWNLOAD_DIR, name)
    os.makedirs(dest_dir, exist_ok=True)

    pending = [url for url in files if needs_download(dest_dir, url)]
    if not pending:
        print(f"{name}: all {len(files)} files present.")
        return True

    print(f"{name}: downloading {len(pending)} of {len(files)} files.")
    return download_files_with_aria2(pending, dest_dir)


def check_for_updates():
    """Checks for a newer chart version and downloads it. Returns False if a retry is needed."""
    remote_version = get_remote_version()
    if not remote_version:
        return False

    local_version = get_local_version()
    if local_version is not None and int(remote_version) <= int(local_version):
        print("Local version is up-to-date.")
        return True

    print(f"New version found: {remote_version} (local: {local_version})")
    if sync_directory(remote_version):
        save_local_version(remote_version)
        return True

    print(f"Version {remote_version} is not fully downloaded yet.")
    return False


def check_for_static():
    """Makes sure the static files are present. Returns False if a retry is needed."""
    return sync_directory("static")


def main():
    print(f"****Using {BASE_URL} as source.****")
    while True:
        try:
            ok = check_for_updates()
            ok = check_for_static() and ok  # always run both checks
        except Exception as e:  # keep the loop alive whatever goes wrong
            print(f"Unexpected error: {e!r}")
            ok = False

        if ok:
            print(f"Next check in {CHECK_INTERVAL_HOURS:g} hours.")
            time.sleep(CHECK_INTERVAL_HOURS * 3600)
        else:
            print(f"Retrying in {RETRY_MINUTES:g} minutes.")
            time.sleep(RETRY_MINUTES * 60)


if __name__ == "__main__":
    main()
