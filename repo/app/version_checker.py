import os
from glob import glob
import time
import subprocess
import requests
from bs4 import BeautifulSoup
from yarl import URL
import re

# Constants
VERSION_URL = "http://www.apps4av.org/regions/version.php"
BASE_URL = URL(os.environ["REPO"])
CHECK_INTERVAL_DAYS = 30
VERSION_FILE = "/config/www/regions/version.php"  # Local version file
STATIC_PATH = "/config/www/regions/static"
INPUT_FILE = "input.txt"
DOWNLOAD_DIR = "/config/www/regions"  # Directory for downloading files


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
        subprocess.run(
            ["aria2c", "-i", INPUT_FILE, "-d", download_path, "--continue=true"],
            check=True,
        )
        print(f"Downloaded files to {download_path}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"Error running aria2c: {e}")
        return False


def get_local_version():
    """Reads the locally stored version number, or None if missing/invalid."""
    if os.path.exists(VERSION_FILE):
        with open(VERSION_FILE, "r") as f:
            value = f.read().strip()
        if value.isdigit():
            return value
    return None


def check_for_updates():
    """Main logic for checking and updating files."""
    remote_version = get_remote_version()
    if not remote_version:
        return

    local_version = get_local_version()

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
            print("No files found to update.")
    else:
        print("Local version is up-to-date.")

def check_for_static():
    local_static = get_local_static()
    if not local_static:
        print("Local static files not found.")
        files = fetch_files_from_directory("static")
        if files:
            save_to_input_file(files)
            download_files_with_aria2("static")
        else:
            print("No files found to update.")
    else:
        print("Local static files are up-to-date.")


if __name__ == "__main__":
    print(f'****Using {BASE_URL} as source.****')
    while True:
        check_for_updates()
        check_for_static()
        time.sleep(CHECK_INTERVAL_DAYS * 24 * 60 * 60)
