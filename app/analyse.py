"""
GitHub Profile Analyser — Analysis & Scoring Engine
====================================================
This module transforms raw GitHub API data into structured insights and a
weighted developer score. It is deliberately decoupled from Flask and the
fetch layer so it can be unit-tested in isolation.

Scoring formula (total: 100 points):
  ┌──────────────────────────────────┬────────┐
  │ Category                         │ Weight │
  ├──────────────────────────────────┼────────┤
  │ Language diversity               │  20 pts│
  │ Activity recency                 │  20 pts│
  │ Documentation quality            │  20 pts│
  │ Community traction (★ + forks)   │  20 pts│
  │ Profile completeness             │  20 pts│
  └──────────────────────────────────┴────────┘
"""

import math
from datetime import datetime, timezone
from typing import Optional

from app.utils import (
    days_since,
    account_age_string,
    format_date_human,
    top_n_sorted,
    safe_pct,
)


# ══════════════════════════════════════════════════════════════════════════════
# SCORING HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _score_language_diversity(repos: list) -> int:
    """
    Award up to 20 points for the breadth of languages used across all
    non-fork repositories.

    Scoring scale:
        1 language  →  4 pts
        2–3 langs   →  8 pts
        4–5 langs   → 12 pts
        6–8 langs   → 16 pts
        9+ langs    → 20 pts

    Args:
        repos (list): List of repo dicts from the fetch layer.

    Returns:
        int: Score between 0 and 20 (inclusive).
    """
    # Gather unique non-empty language names from original repos
    unique_langs = {
        r["language"]
        for r in repos
        if r.get("language") and not r.get("fork", False)
    }
    count = len(unique_langs)

    if count >= 9:
        return 20
    elif count >= 6:
        return 16
    elif count >= 4:
        return 12
    elif count >= 2:
        return 8
    elif count == 1:
        return 4
    return 0  # no language detected at all


def _score_activity_recency(repos: list) -> int:
    """
    Award up to 20 points based on how recently any repository was pushed to.

    Uses the most recently pushed repo as the reference point, so even
    one active repo earns full recency credit.

    Scoring scale:
        Pushed within 7 days  → 20 pts
        Within 30 days        → 16 pts
        Within 90 days        → 12 pts
        Within 180 days       →  8 pts
        Within 365 days       →  4 pts
        Over 365 days ago     →  0 pts

    Args:
        repos (list): List of repo dicts, each with a "pushed_at" ISO string.

    Returns:
        int: Score between 0 and 20 (inclusive).
    """
    if not repos:
        return 0

    # Find the minimum (most recent) days-since-push across all repos
    push_dates = [r["pushed_at"] for r in repos if r.get("pushed_at")]
    if not push_dates:
        return 0

    # days_since returns a float; find the smallest (most recent)
    min_days = min(days_since(d) for d in push_dates)

    if min_days <= 7:
        return 20
    elif min_days <= 30:
        return 16
    elif min_days <= 90:
        return 12
    elif min_days <= 180:
        return 8
    elif min_days <= 365:
        return 4
    return 0


def _score_documentation_quality(repos: list) -> int:
    """
    Award up to 20 points for the proportion of repositories that have a
    non-empty description field.

    We use description presence as a proxy for documentation effort since
    the GitHub API does not expose whether a README exists without per-repo
    calls (which would exhaust rate limits quickly).

    Scoring: (described_repos / total_repos) × 20, rounded to nearest int.

    Args:
        repos (list): List of repo dicts.

    Returns:
        int: Score between 0 and 20 (inclusive).
    """
    if not repos:
        return 0

    # Only count non-fork repos in the ratio to be fair
    originals = [r for r in repos if not r.get("fork", False)]
    if not originals:
        return 0

    described = sum(1 for r in originals if r.get("description", "").strip())
    ratio = described / len(originals)

    # Scale to 20 and clamp
    return min(20, round(ratio * 20))


def _score_community_traction(repos: list) -> int:
    """
    Award up to 20 points based on total GitHub stars and forks, normalised
    against a reference ceiling to avoid penalising smaller accounts too harshly.

    Normalisation ceilings (tuned empirically):
        Stars:  500 stars  → full star contribution
        Forks:  200 forks  → full fork contribution

    The two contributions are weighted 70 / 30 (stars carry more signal).

    Args:
        repos (list): List of repo dicts.

    Returns:
        int: Score between 0 and 20 (inclusive).
    """
    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    total_forks = sum(r.get("forks_count", 0) for r in repos)

    STAR_CEILING  = 500   # beyond this, full 14 pts for stars
    FORK_CEILING  = 200   # beyond this, full 6 pts for forks
    STAR_WEIGHT   = 14
    FORK_WEIGHT   = 6

    # Use logarithmic scaling so the score isn't entirely dominated by viral repos
    star_score = STAR_WEIGHT * min(1.0, math.log1p(total_stars) / math.log1p(STAR_CEILING))
    fork_score = FORK_WEIGHT * min(1.0, math.log1p(total_forks) / math.log1p(FORK_CEILING))

    return min(20, round(star_score + fork_score))


def _score_profile_completeness(profile: dict) -> int:
    """
    Award up to 20 points for having key profile fields populated.

    Fields and their individual point values:
        bio              → 5 pts
        avatar_url       → 4 pts  (almost always set, but counts)
        location         → 4 pts
        blog             → 4 pts
        twitter_username → 3 pts

    Args:
        profile (dict): Profile dict as returned by fetch.fetch_profile.

    Returns:
        int: Score between 0 and 20 (inclusive).
    """
    score = 0
    if profile.get("bio", "").strip():
        score += 5
    if profile.get("avatar_url", "").strip():
        score += 4
    if profile.get("location", "").strip():
        score += 4
    if profile.get("blog", "").strip():
        score += 4
    if profile.get("twitter_username", "").strip():
        score += 3
    return min(20, score)


def _letter_grade(score: int) -> str:
    """
    Convert a numeric score (0–100) to a letter grade.

    Thresholds:
        90–100 → A+
        80–89  → A
        70–79  → B
        60–69  → C
        50–59  → D
        0–49   → F

    Args:
        score (int): Numeric developer score.

    Returns:
        str: Letter grade string.
    """
    if score >= 90:
        return "A+"
    elif score >= 80:
        return "A"
    elif score >= 70:
        return "B"
    elif score >= 60:
        return "C"
    elif score >= 50:
        return "D"
    return "F"


def _verdict(score: int, profile: dict, repos: list) -> str:
    """
    Generate a single punchy verdict sentence contextualised by the score
    and a quick look at the profile data.

    Args:
        score   (int):  The overall developer score.
        profile (dict): Profile dict from fetch layer.
        repos   (list): Repo list from fetch layer.

    Returns:
        str: A one-line verdict string.
    """
    name = profile.get("name") or profile.get("login", "This developer")
    repo_count = len(repos)

    if score >= 90:
        return f"{name} is an exceptionally active, well-documented, and community-respected developer."
    elif score >= 75:
        return f"{name} has a strong, diverse profile with good community engagement across {repo_count} repositories."
    elif score >= 60:
        return f"{name} shows solid technical range — a few profile tweaks would push this score significantly higher."
    elif score >= 45:
        return f"{name} is building momentum; more consistent activity and documentation would make a strong impact."
    elif repo_count == 0:
        return f"{name} has a fresh account with no public repositories yet."
    else:
        return f"{name} has an early-stage profile — there's plenty of room to grow."


# ══════════════════════════════════════════════════════════════════════════════
# AGGREGATE STATS HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _compute_language_stats(repos: list) -> dict:
    """
    Compute two language rankings:
      1. By repo count — how many repos use each language.
      2. By bytes    — total kilobytes per language (from the repo.size field,
                        which is a rough proxy since per-repo language API calls
                        would exceed rate limits quickly).

    Note: GitHub's repo.size is the total repo size in KB, not per-language.
    We use repo.size weighted by language as a proxy. For exact byte breakdown
    the caller should invoke fetch.fetch_languages_for_all_repos separately.

    Args:
        repos (list): Repo dicts from the fetch layer.

    Returns:
        dict: {
            "by_count": [{"language": "Python", "count": 12}, ...],
            "by_bytes": [{"language": "Python", "bytes": 345678}, ...]
        }
        Both lists contain the top 5 entries, sorted descending.
    """
    count_map: dict[str, int] = {}
    size_map:  dict[str, int] = {}

    for repo in repos:
        lang = repo.get("language", "")
        if not lang:
            continue  # skip repos with undetected language
        size = repo.get("size", 0)

        count_map[lang] = count_map.get(lang, 0) + 1
        size_map[lang]  = size_map.get(lang, 0) + size

    # Sort descending and take top 5
    by_count = top_n_sorted(count_map, key_name="language", value_name="count", n=5)
    by_bytes = top_n_sorted(size_map, key_name="language", value_name="bytes", n=5)

    return {"by_count": by_count, "by_bytes": by_bytes}


def _most_starred_repo(repos: list) -> Optional[dict]:
    """
    Return the repository with the highest stargazers_count.

    Args:
        repos (list): Repo dicts.

    Returns:
        Optional[dict]: The repo dict with the most stars, or None if empty.
    """
    if not repos:
        return None
    return max(repos, key=lambda r: r.get("stargazers_count", 0))


def _most_recent_repo(repos: list) -> Optional[dict]:
    """
    Return the repository that was pushed to most recently.

    Args:
        repos (list): Repo dicts.

    Returns:
        Optional[dict]: The repo dict with the most recent pushed_at, or None.
    """
    dated = [r for r in repos if r.get("pushed_at")]
    if not dated:
        return None
    # ISO 8601 strings sort lexicographically, so max() gives the most recent
    return max(dated, key=lambda r: r["pushed_at"])


def _average_days_since_push(repos: list) -> float:
    """
    Calculate the mean number of days since the last push across all repos.

    Args:
        repos (list): Repo dicts.

    Returns:
        float: Mean days since last push, rounded to one decimal. Returns 0.0
               if no repos have push dates.
    """
    push_dates = [r["pushed_at"] for r in repos if r.get("pushed_at")]
    if not push_dates:
        return 0.0
    avg = sum(days_since(d) for d in push_dates) / len(push_dates)
    return round(avg, 1)


# ══════════════════════════════════════════════════════════════════════════════
# MAIN ANALYSIS ENTRY POINT
# ══════════════════════════════════════════════════════════════════════════════

def build_analysis(profile: dict, repos: list) -> dict:
    """
    Build the complete analysis payload from a raw GitHub profile dict and
    a list of repo dicts.

    This is the single public function that routes.py calls. It orchestrates
    all scoring, aggregation, and insight generation.

    Args:
        profile (dict): Profile dict as returned by fetch.fetch_profile.
        repos   (list): List of repo dicts from fetch.fetch_repos.

    Returns:
        dict: A comprehensive analysis payload with keys:
              profile, repos, stats, score, empty_profile.
              See inline comments for sub-structure details.
    """
    # ── Flag empty profiles so the frontend can render a graceful state ─────
    empty_profile = len(repos) == 0

    # ── Compute individual score components ─────────────────────────────────
    lang_score    = _score_language_diversity(repos)
    recency_score = _score_activity_recency(repos)
    docs_score    = _score_documentation_quality(repos)
    traction_score= _score_community_traction(repos)
    profile_score = _score_profile_completeness(profile)

    total_score = lang_score + recency_score + docs_score + traction_score + profile_score

    # ── Aggregate repository stats ───────────────────────────────────────────
    total_stars = sum(r.get("stargazers_count", 0) for r in repos)
    total_forks = sum(r.get("forks_count", 0) for r in repos)

    # Count repos that have a description vs those that don't
    described_count = sum(1 for r in repos if r.get("description", "").strip())
    no_description_count = len(repos) - described_count

    # How many are forks vs original?
    fork_count     = sum(1 for r in repos if r.get("fork", False))
    original_count = len(repos) - fork_count

    # ── Language analysis ────────────────────────────────────────────────────
    language_stats = _compute_language_stats(repos)

    # ── Highlight repos ──────────────────────────────────────────────────────
    starred_repo = _most_starred_repo(repos)
    recent_repo  = _most_recent_repo(repos)

    # ── Timing stats ────────────────────────────────────────────────────────
    avg_days = _average_days_since_push(repos)
    age_str  = account_age_string(profile.get("created_at", ""))

    # ── Enrich repo list with human-readable dates for the frontend ──────────
    enriched_repos = []
    for r in repos:
        enriched = dict(r)  # shallow copy to avoid mutating the input
        enriched["pushed_at_human"] = format_date_human(r.get("pushed_at", ""))
        enriched["days_since_push"] = round(days_since(r.get("pushed_at", "")), 1)
        enriched_repos.append(enriched)

    # ── Assemble and return the full payload ─────────────────────────────────
    return {
        # Raw profile data (augmented with computed age string)
        "profile": {
            **profile,
            "account_age": age_str,
        },

        # Full enriched repo list (used by the sortable table)
        "repos": enriched_repos,

        # Aggregated statistics used by charts and summary cards
        "stats": {
            "total_repos":          len(repos),
            "original_repos":       original_count,
            "fork_repos":           fork_count,
            "total_stars":          total_stars,
            "total_forks":          total_forks,
            "described_repos":      described_count,
            "no_description_repos": no_description_count,
            "description_ratio":    safe_pct(described_count, len(repos)),
            "avg_days_since_push":  avg_days,
            "languages":            language_stats,
            "most_starred_repo":    starred_repo,
            "most_recent_repo":     recent_repo,
        },

        # Developer score breakdown
        "score": {
            "total":     total_score,
            "grade":     _letter_grade(total_score),
            "verdict":   _verdict(total_score, profile, repos),
            "breakdown": {
                "language_diversity":    lang_score,
                "activity_recency":      recency_score,
                "documentation_quality": docs_score,
                "community_traction":    traction_score,
                "profile_completeness":  profile_score,
            },
        },

        # Flag for the frontend to render an empty-state UI
        "empty_profile": empty_profile,
    }
