"""
GitHub Profile Analyser — GitHub API Fetch Layer
=================================================
All HTTP calls to the GitHub REST API v3 live here. This module is
intentionally side-effect-free: it only reads from the API and returns
plain Python dicts. No Flask context is imported or assumed.

Rate limit notes:
  - Unauthenticated: 60 requests / hour
  - Authenticated (GITHUB_TOKEN set): 5,000 requests / hour
  The token is optional but strongly recommended for production use.
"""

import requests
from datetime import datetime, timezone
from typing import Optional


# ── Shared session for connection pooling across requests ───────────────────
_session = requests.Session()
_session.headers.update({
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
})

# Base URL for all GitHub REST API v3 calls
GITHUB_API_BASE = "https://api.github.com"


# ══════════════════════════════════════════════════════════════════════════════
# INTERNAL HELPERS
# ══════════════════════════════════════════════════════════════════════════════

def _build_headers(token: str) -> dict:
    """
    Build HTTP headers for a GitHub API request, injecting the Bearer token
    if one is configured.

    Args:
        token (str): A GitHub Personal Access Token, or empty string for
                     unauthenticated access.

    Returns:
        dict: Headers dict ready for requests.get / requests.post.
    """
    headers = {}
    if token:
        # Authenticated requests raise the rate limit to 5,000/hour
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _handle_response_error(response: requests.Response) -> Optional[dict]:
    """
    Inspect a GitHub API response for error conditions and return a
    standardised error dict if one is detected, or None if the response is OK.

    Handles:
        - 404: user/resource not found
        - 403 / 429: rate limited (GitHub uses 403 for primary rate limit)
        - Any other non-2xx code

    Args:
        response (requests.Response): The raw response from requests.

    Returns:
        Optional[dict]: An error dict like {"error": "...", ...} or None.
    """
    status = response.status_code

    if status == 404:
        return {"error": "User not found"}

    if status in (403, 429):
        # GitHub returns rate-limit reset time in a Unix epoch header
        reset_epoch = response.headers.get("X-RateLimit-Reset", "")
        reset_at = ""
        if reset_epoch:
            # Convert Unix epoch to a human-readable ISO 8601 UTC string
            reset_at = datetime.fromtimestamp(
                int(reset_epoch), tz=timezone.utc
            ).isoformat()
        return {"error": "Rate limited", "reset_at": reset_at}

    if not response.ok:
        # Catch-all for 5xx and other unexpected codes
        return {"error": f"GitHub API error {status}"}

    return None  # No error — caller can safely call response.json()


# ══════════════════════════════════════════════════════════════════════════════
# PUBLIC FETCH FUNCTIONS
# ══════════════════════════════════════════════════════════════════════════════

def fetch_profile(username: str, token: str = "") -> dict:
    """
    Fetch the public profile for a GitHub user.

    Calls: GET /users/{username}

    Args:
        username (str): The GitHub login handle (e.g. "torvalds").
        token    (str): Optional GitHub PAT for higher rate limits.

    Returns:
        dict: On success — a subset of the GitHub user object with fields:
              login, name, bio, avatar_url, followers, following,
              public_repos, created_at, location, blog, twitter_username,
              html_url.
              On failure — {"error": "<reason>", ...}.
    """
    url = f"{GITHUB_API_BASE}/users/{username}"

    try:
        response = _session.get(url, headers=_build_headers(token), timeout=10)
    except requests.exceptions.ConnectionError:
        # DNS failure, no network, or GitHub is genuinely unreachable
        return {"error": "GitHub API unreachable"}
    except requests.exceptions.Timeout:
        return {"error": "GitHub API unreachable"}

    # Check for API-level errors before parsing JSON
    error = _handle_response_error(response)
    if error:
        return error

    raw = response.json()

    # ── Extract only the fields the analyser needs ──────────────────────────
    return {
        "login":            raw.get("login", ""),
        "name":             raw.get("name") or "",
        "bio":              raw.get("bio") or "",
        "avatar_url":       raw.get("avatar_url", ""),
        "followers":        raw.get("followers", 0),
        "following":        raw.get("following", 0),
        "public_repos":     raw.get("public_repos", 0),
        "created_at":       raw.get("created_at", ""),
        "location":         raw.get("location") or "",
        "blog":             raw.get("blog") or "",
        "twitter_username": raw.get("twitter_username") or "",
        "html_url":         raw.get("html_url", ""),
        "company":          raw.get("company") or "",
        "hireable":         raw.get("hireable"),
    }


def fetch_repos(username: str, token: str = "") -> dict:
    """
    Fetch up to 100 public repositories for a GitHub user, sorted by most
    recently updated. GitHub's API is paginated at 100 items per page; we
    fetch page 1 only (sufficient for the analysis).

    Calls: GET /users/{username}/repos?sort=updated&per_page=100&page=1

    Args:
        username (str): The GitHub login handle.
        token    (str): Optional GitHub PAT for higher rate limits.

    Returns:
        dict: On success — {"repos": [<list of repo dicts>]}.
              Each repo dict contains: name, description, language,
              stargazers_count, forks_count, open_issues_count, pushed_at,
              topics, has_wiki, license, homepage, fork, html_url, size.
              On failure — {"error": "<reason>", ...}.
    """
    url = f"{GITHUB_API_BASE}/users/{username}/repos"
    params = {
        "sort":     "updated",   # most recently modified first
        "per_page": 100,         # GitHub's maximum items per page
        "page":     1,
    }

    try:
        response = _session.get(
            url,
            headers=_build_headers(token),
            params=params,
            timeout=15,          # repos endpoint can be slower than profile
        )
    except requests.exceptions.ConnectionError:
        return {"error": "GitHub API unreachable"}
    except requests.exceptions.Timeout:
        return {"error": "GitHub API unreachable"}

    error = _handle_response_error(response)
    if error:
        return error

    raw_repos = response.json()

    # ── Normalise each repo into a consistent shape ─────────────────────────
    repos = []
    for r in raw_repos:
        # We exclude forks by default so that language stats reflect original work;
        # the fork flag is still included so callers can choose to include them.
        repos.append({
            "name":              r.get("name", ""),
            "description":       r.get("description") or "",
            "language":          r.get("language") or "",
            "stargazers_count":  r.get("stargazers_count", 0),
            "forks_count":       r.get("forks_count", 0),
            "open_issues_count": r.get("open_issues_count", 0),
            "pushed_at":         r.get("pushed_at") or "",
            "topics":            r.get("topics") or [],
            "has_wiki":          r.get("has_wiki", False),
            "license":           (r.get("license") or {}).get("name", ""),
            "homepage":          r.get("homepage") or "",
            "fork":              r.get("fork", False),
            "html_url":          r.get("html_url", ""),
            "size":              r.get("size", 0),  # kilobytes reported by GitHub
        })

    return {"repos": repos}


def fetch_repo_languages(username: str, repo_name: str, token: str = "") -> dict:
    """
    Fetch the byte-count breakdown of programming languages for a single repo.

    Calls: GET /repos/{owner}/{repo}/languages

    Args:
        username  (str): The repository owner's GitHub login.
        repo_name (str): The repository name.
        token     (str): Optional GitHub PAT.

    Returns:
        dict: On success — {"languages": {"Python": 12345, "JavaScript": 678}}.
              Language names map to byte counts as reported by GitHub's
              Linguist library.
              On failure — {"error": "<reason>"}.
    """
    url = f"{GITHUB_API_BASE}/repos/{username}/{repo_name}/languages"

    try:
        response = _session.get(url, headers=_build_headers(token), timeout=10)
    except (requests.exceptions.ConnectionError, requests.exceptions.Timeout):
        return {"error": "GitHub API unreachable"}

    error = _handle_response_error(response)
    if error:
        return error

    return {"languages": response.json()}


def fetch_languages_for_all_repos(
    username: str, repos: list, token: str = ""
) -> dict:
    """
    Aggregate language byte counts across all non-fork repositories.

    Iterates over the provided repo list and calls fetch_repo_languages for
    each non-fork repo. This can consume multiple API requests; keep in mind
    the unauthenticated rate limit of 60 req/hour.

    To be conservative, we cap the number of language requests at 30 repos.
    For users with more repos, we sample the 30 most recently updated.

    Args:
        username (str): The GitHub login handle.
        repos    (list): List of repo dicts as returned by fetch_repos.
        token    (str): Optional GitHub PAT.

    Returns:
        dict: {"languages_by_bytes": {"Python": 123456, "JavaScript": 78900}}
              Aggregated across all sampled non-fork repos.
    """
    # ── Filter to original (non-fork) repos and cap at 30 ──────────────────
    original_repos = [r for r in repos if not r.get("fork", False)]
    sampled = original_repos[:30]  # already sorted by updated desc

    aggregated: dict[str, int] = {}

    for repo in sampled:
        result = fetch_repo_languages(username, repo["name"], token)
        if "error" in result:
            # Don't abort everything on a single repo failure — skip it
            continue
        for lang, byte_count in result["languages"].items():
            aggregated[lang] = aggregated.get(lang, 0) + byte_count

    return {"languages_by_bytes": aggregated}
