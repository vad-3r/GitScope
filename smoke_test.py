"""
smoke_test.py — Quick integration test for the analysis pipeline.
Run with: .venv\Scripts\python smoke_test.py
"""

import sys
sys.path.insert(0, ".")

from app.analyse import build_analysis
from app.utils import days_since, account_age_string, format_date_human, safe_pct, top_n_sorted, human_number

# ── Test utils ──────────────────────────────────────────────────────────────
print("=== Utils ===")
print("days_since:", round(days_since("2024-01-01T00:00:00Z"), 0))
print("account_age:", account_age_string("2011-09-03T15:26:22Z"))
print("format_date:", format_date_human("2021-06-14T18:35:22Z"))
print("safe_pct:", safe_pct(7, 10))
print("top_n:", top_n_sorted({"Python": 12, "JavaScript": 8, "Go": 3}, "lang", "count", 2))
print("human_number:", human_number(1500), human_number(2_100_000))
print()

# ── Test analysis pipeline ──────────────────────────────────────────────────
print("=== Analysis Pipeline ===")
profile = {
    "login": "testuser", "name": "Test User", "bio": "I write code",
    "avatar_url": "https://example.com/avatar.jpg", "followers": 120,
    "following": 30, "public_repos": 15, "created_at": "2018-04-01T12:00:00Z",
    "location": "Cape Town", "blog": "https://example.com",
    "twitter_username": "testuser", "html_url": "https://github.com/testuser",
    "company": "", "hireable": None
}
repos = [
    {
        "name": "proj-a", "description": "Cool project", "language": "Python",
        "stargazers_count": 45, "forks_count": 12, "open_issues_count": 2,
        "pushed_at": "2024-11-15T10:00:00Z", "topics": [], "has_wiki": False,
        "license": "MIT", "homepage": "", "fork": False,
        "html_url": "https://github.com/testuser/proj-a", "size": 2048
    },
    {
        "name": "proj-b", "description": "", "language": "JavaScript",
        "stargazers_count": 8, "forks_count": 3, "open_issues_count": 0,
        "pushed_at": "2024-08-01T10:00:00Z", "topics": [], "has_wiki": False,
        "license": "", "homepage": "", "fork": False,
        "html_url": "https://github.com/testuser/proj-b", "size": 512
    },
    {
        "name": "proj-c", "description": "Another project", "language": "Go",
        "stargazers_count": 200, "forks_count": 40, "open_issues_count": 5,
        "pushed_at": "2025-01-10T10:00:00Z", "topics": [], "has_wiki": True,
        "license": "Apache-2.0", "homepage": "", "fork": False,
        "html_url": "https://github.com/testuser/proj-c", "size": 3072
    },
]

result = build_analysis(profile, repos)
s = result["score"]

print(f"Score: {s['total']}/100  Grade: {s['grade']}")
print(f"Verdict: {s['verdict']}")
print(f"Breakdown: {s['breakdown']}")
print(f"Top langs by count: {result['stats']['languages']['by_count']}")
print(f"Total stars: {result['stats']['total_stars']}")
print(f"empty_profile: {result['empty_profile']}")
print(f"Account age: {result['profile']['account_age']}")
print()

# ── Test empty profile edge case ────────────────────────────────────────────
print("=== Empty Profile Edge Case ===")
empty_result = build_analysis(profile, [])
print(f"empty_profile flag: {empty_result['empty_profile']}")
print(f"Score with no repos: {empty_result['score']['total']}")
print()

# ── Test Flask app creation and routes ──────────────────────────────────────
print("=== Flask App ===")
from app import create_app
app = create_app()
routes = sorted([str(r) for r in app.url_map.iter_rules()])
print("Routes registered:", routes)
print()

print("All tests PASSED!")
