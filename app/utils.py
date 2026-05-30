"""
GitHub Profile Analyser — Utility / Helper Functions
=====================================================
Small, pure helper functions shared across the backend modules.
No Flask context, no external API calls — purely computational.
"""

from datetime import datetime, timezone
from typing import Any, Optional


# ══════════════════════════════════════════════════════════════════════════════
# DATE & TIME HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _parse_iso(dt_str: str) -> Optional[datetime]:
    """
    Parse an ISO 8601 datetime string (as returned by the GitHub API) into an
    aware Python datetime object in UTC.

    GitHub returns timestamps in the form "2021-06-14T18:35:22Z".

    Args:
        dt_str (str): ISO 8601 string, e.g. "2021-06-14T18:35:22Z".

    Returns:
        Optional[datetime]: A timezone-aware datetime or None on parse failure.
    """
    if not dt_str:
        return None
    try:
        # Python 3.7+ handles the trailing 'Z' via %z only from 3.11+;
        # replace Z with +00:00 for broadest compatibility.
        normalised = dt_str.replace("Z", "+00:00")
        return datetime.fromisoformat(normalised)
    except (ValueError, AttributeError):
        return None


def days_since(dt_str: str) -> float:
    """
    Calculate the number of days elapsed since a given ISO 8601 datetime.

    Args:
        dt_str (str): ISO 8601 datetime string from the GitHub API.

    Returns:
        float: Number of days (can include fractional days). Returns 999999.0
               if the string cannot be parsed, so callers can safely use
               this value in comparisons without crashing.
    """
    parsed = _parse_iso(dt_str)
    if parsed is None:
        return 999_999.0  # Sentinel — treat unparsable dates as very old

    # now() must be timezone-aware to compare with an aware datetime
    delta = datetime.now(tz=timezone.utc) - parsed
    return delta.total_seconds() / 86_400  # Convert seconds → days


def account_age_string(created_at: str) -> str:
    """
    Convert a GitHub account creation timestamp into a human-readable age
    string like "3 years, 4 months".

    Args:
        created_at (str): ISO 8601 datetime string (the GitHub created_at field).

    Returns:
        str: Human-readable age, or "Unknown" if the date cannot be parsed.
    """
    parsed = _parse_iso(created_at)
    if parsed is None:
        return "Unknown"

    now = datetime.now(tz=timezone.utc)
    delta = now - parsed

    total_days = delta.days
    years  = total_days // 365
    months = (total_days % 365) // 30

    parts = []
    if years > 0:
        parts.append(f"{years} year{'s' if years != 1 else ''}")
    if months > 0:
        parts.append(f"{months} month{'s' if months != 1 else ''}")

    # Edge case: account created this month
    if not parts:
        days = total_days
        parts.append(f"{days} day{'s' if days != 1 else ''}")

    return ", ".join(parts)


def format_date_human(dt_str: str) -> str:
    """
    Format an ISO 8601 date string as a friendly, abbreviated date for display
    in the UI (e.g. "14 Jun 2021").

    Uses cross-platform formatting: strips the leading zero from the day
    manually instead of relying on %-d (Linux) or %#d (Windows).

    Args:
        dt_str (str): ISO 8601 datetime string.

    Returns:
        str: Formatted date string, or "—" if parsing fails.
    """
    parsed = _parse_iso(dt_str)
    if parsed is None:
        return "—"
    # %d gives zero-padded day; lstrip removes leading zero for "1 Jan" not "01 Jan"
    day   = str(parsed.day)           # cross-platform: just use .day directly
    month = parsed.strftime("%b")     # abbreviated month name
    year  = parsed.strftime("%Y")
    return f"{day} {month} {year}"


def format_date_relative(dt_str: str) -> str:
    """
    Return a relative time string for a date, e.g. "3 days ago", "2 months ago".

    Args:
        dt_str (str): ISO 8601 datetime string.

    Returns:
        str: Relative time string, or "—" if parsing fails.
    """
    elapsed = days_since(dt_str)
    if elapsed >= 999_990:
        return "—"

    if elapsed < 1:
        return "today"
    elif elapsed < 7:
        d = int(elapsed)
        return f"{d} day{'s' if d != 1 else ''} ago"
    elif elapsed < 30:
        w = int(elapsed / 7)
        return f"{w} week{'s' if w != 1 else ''} ago"
    elif elapsed < 365:
        m = int(elapsed / 30)
        return f"{m} month{'s' if m != 1 else ''} ago"
    else:
        y = int(elapsed / 365)
        return f"{y} year{'s' if y != 1 else ''} ago"


# ══════════════════════════════════════════════════════════════════════════════
# NUMBER & RATIO HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def safe_pct(numerator: int, denominator: int) -> float:
    """
    Calculate a percentage safely, avoiding ZeroDivisionError.

    Args:
        numerator   (int): The part.
        denominator (int): The whole.

    Returns:
        float: Percentage rounded to one decimal place (0.0–100.0).
               Returns 0.0 if denominator is zero.
    """
    if denominator == 0:
        return 0.0
    return round((numerator / denominator) * 100, 1)


def clamp(value: float, lo: float, hi: float) -> float:
    """
    Clamp a float value between a lower and upper bound.

    Args:
        value (float): The value to clamp.
        lo    (float): Minimum allowed value.
        hi    (float): Maximum allowed value.

    Returns:
        float: The clamped value.
    """
    return max(lo, min(hi, value))


def top_n_sorted(
    mapping: dict,
    key_name: str,
    value_name: str,
    n: int = 5,
) -> list:
    """
    Convert a {label: count} mapping into a list of dicts sorted by value
    descending, truncated to the top n entries.

    Args:
        mapping    (dict): A flat dict mapping string labels to numeric values.
        key_name   (str):  Name to use for the label key in output dicts.
        value_name (str):  Name to use for the value key in output dicts.
        n          (int):  Maximum number of entries to return.

    Returns:
        list: E.g. [{"language": "Python", "count": 12}, ...]
    """
    # Sort descending by value, then alphabetically by label for stability
    sorted_items = sorted(mapping.items(), key=lambda kv: (-kv[1], kv[0]))
    return [
        {key_name: label, value_name: value}
        for label, value in sorted_items[:n]
    ]


def human_number(n: int) -> str:
    """
    Format a large integer into a compact human-readable string.

    Examples:
        999      → "999"
        1_500    → "1.5k"
        1_000_000 → "1.0M"

    Args:
        n (int): The number to format.

    Returns:
        str: Compact string representation.
    """
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    elif n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)
