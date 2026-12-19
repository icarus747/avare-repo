"""Disk housekeeping for avare-repo: which old chart cycles can go, and how much room there is.

Everything in here is plain logic with no network or Docker in it, so it can be unit tested.
"""
import os
import shutil

from airac import effective_date


def plan_prune(folders, served, keep_previous=0):
    """Decides which chart cycle folders are no longer needed.

    folders:       folder names found in the download directory.
    served:        the cycle version.php points at right now. It is never pruned, and
                   neither is anything newer (the prefetched next cycle).
    keep_previous: how many of the older cycles to keep as a safety net.

    Only folders that are real cycle numbers (YYNN) and older than the served cycle
    are candidates; anything else (static/, stray files, odd names) is left alone.
    Returns the folder names to delete, oldest first.
    """
    try:
        cutoff = effective_date(served)
    except (TypeError, ValueError):
        return []  # can't tell what is being served, so delete nothing

    older = []
    for name in folders:
        if name == served:
            continue
        try:
            start = effective_date(name)
        except (TypeError, ValueError):
            continue  # not a cycle folder
        if start < cutoff:
            older.append((start, name))
    older.sort()

    keep = max(int(keep_previous), 0)
    return [name for _, name in older[:max(len(older) - keep, 0)]]


def dir_size(path):
    """Total size in bytes of the regular files under path."""
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.lstat(os.path.join(root, name)).st_size
            except OSError:
                pass
    return total


def free_bytes(path):
    """Free space in bytes on the filesystem that holds path (or its nearest existing parent)."""
    path = os.path.abspath(path)
    while not os.path.exists(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    return shutil.disk_usage(path).free


def has_room(free, needed, reserve):
    """True if downloading `needed` bytes still leaves at least `reserve` bytes free."""
    return free - needed >= reserve


def format_size(size):
    """1610612736 -> '1.5 GB'."""
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
