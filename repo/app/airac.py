"""AIRAC cycle arithmetic for Avare data versions.

Avare's chart/data folders are named YYNN: YY is the year and NN the AIRAC cycle
number within that year (2612 = 12th cycle of 2026). Cycles last 28 days and
every cycle starts on a date that is a multiple of 28 days from any other, so the
validity dates can be worked out from the number alone. Nothing inside the data
files (databases.zip etc.) says when they are valid.

    2612 is valid from 2026-11-26 until 2026-12-24
    2613 is valid from 2026-12-24 until 2027-01-21
    2701 is valid from 2027-01-21 (the first cycle of 2027)
"""
import re
from datetime import date, datetime, time, timedelta

CYCLE_DAYS = 28

# Effective date of cycle 2601. Every other cycle date is a multiple of 28 days from it.
ANCHOR = date(2026, 1, 22)


def _first_cycle_of_year(year):
    """The first cycle date on or after January 1st of the year."""
    days = (date(year, 1, 1) - ANCHOR).days
    return ANCHOR + timedelta(days=CYCLE_DAYS * -(-days // CYCLE_DAYS))  # round up


def effective_date(version):
    """'2613' -> date(2026, 12, 24). Raises ValueError if it isn't a real cycle number."""
    if not re.fullmatch(r"\d{4}", version):
        raise ValueError(f"{version!r} is not a YYNN cycle number")
    year, number = 2000 + int(version[:2]), int(version[2:])
    start = _first_cycle_of_year(year) + timedelta(days=CYCLE_DAYS * (number - 1))
    if number < 1 or start.year != year:
        raise ValueError(f"{version!r} is not a cycle of {year}")
    return start


def cycle_start(day):
    """The effective date of the cycle that is valid on the given day."""
    return ANCHOR + timedelta(days=CYCLE_DAYS * ((day - ANCHOR).days // CYCLE_DAYS))


def version_for(day):
    """The cycle number that is valid on the given day: date(2026, 12, 14) -> '2612'."""
    start = cycle_start(day)
    number = (start - _first_cycle_of_year(start.year)).days // CYCLE_DAYS + 1
    return f"{start.year % 100:02d}{number:02d}"


def describe(version):
    """'valid 2026-11-26 until 2026-12-24', or '' if the version isn't a cycle number."""
    try:
        start = effective_date(version)
    except ValueError:
        return ""
    return f"valid {start:%Y-%m-%d} until {start + timedelta(days=CYCLE_DAYS):%Y-%m-%d}"


def select_versions(versions, today, policy="valid", prefetch=True):
    """Decides which version folder is current and which one to download ahead of time.

    versions: the folder names found on the server.
    policy:   "valid"  - current is the newest version whose cycle has started
              "latest" - current is simply the highest number (the old behavior)
    Returns (current, upcoming). upcoming is the next cycle that has been published
    but isn't valid yet (None if there is none, or prefetch is off or policy is "latest").
    """
    ordered = sorted(versions, key=int)
    if not ordered:
        return None, None
    if policy == "latest":
        return ordered[-1], None

    dated = []
    for version in ordered:
        try:
            dated.append((effective_date(version), version))
        except ValueError:
            pass  # not a cycle number, so there's nothing to compare against today
    if not dated:
        return ordered[-1], None
    dated.sort()

    started = [v for d, v in dated if d <= today]
    future = [v for d, v in dated if d > today]
    if started:
        current = started[-1]  # the newest cycle that has begun
    else:
        current = future.pop(0)  # everything is in the future: use the soonest
    upcoming = future[0] if (future and prefetch) else None
    return current, upcoming


def seconds_until_next_cycle(now):
    """Seconds from now (local time) until just after midnight on the next cycle's first day."""
    next_start = cycle_start(now.date()) + timedelta(days=CYCLE_DAYS)
    target = datetime.combine(next_start, time.min) + timedelta(seconds=60)
    return (target - now).total_seconds()
