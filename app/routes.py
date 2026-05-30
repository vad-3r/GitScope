"""
GitHub Profile Analyser — Flask Routes
=======================================
All HTTP endpoints live here. The routes blueprint is registered in the
app factory (app/__init__.py). Keeps routing logic separate from data
fetching and analysis concerns.
"""

import json
from flask import Blueprint, request, jsonify, render_template, current_app, abort

from app.fetch import fetch_profile, fetch_repos
from app.analyse import build_analysis

# ── Blueprint definition ────────────────────────────────────────────────────
main = Blueprint("main", __name__)


# ══════════════════════════════════════════════════════════════════════════════
# LANDING PAGE
# ══════════════════════════════════════════════════════════════════════════════

@main.route("/", methods=["GET"])
def index():
    """
    Serve the landing / search page.

    Returns:
        Response: Rendered index.html template.
    """
    return render_template("index.html")


# ══════════════════════════════════════════════════════════════════════════════
# ANALYSIS ENDPOINT  (called by frontend JavaScript via fetch())
# ══════════════════════════════════════════════════════════════════════════════

@main.route("/analyse", methods=["POST"])
def analyse():
    """
    Accept a GitHub username, fetch data from the GitHub API, run the
    analysis pipeline, and return a structured JSON payload.

    Request body (JSON):
        { "username": "<github_username>" }

    Returns:
        JSON response containing the full analysis dict, or an error dict
        with an appropriate HTTP status code.

    Error responses:
        404 — { "error": "User not found" }
        403 — { "error": "Rate limited", "reset_at": "<ISO timestamp>" }
        408 — { "error": "GitHub API unreachable" }
        400 — { "error": "username is required" }
    """
    # ── Parse and validate request body ────────────────────────────────────
    data = request.get_json(silent=True)  # silent=True avoids 400 on bad JSON
    if not data or not data.get("username", "").strip():
        return jsonify({"error": "username is required"}), 400

    username = data["username"].strip()

    # ── Retrieve the optional GitHub token from app config ─────────────────
    token = current_app.config.get("GITHUB_TOKEN", "")

    # ── Fetch GitHub profile ────────────────────────────────────────────────
    profile_result = fetch_profile(username, token)

    # Propagate any API error up to the client immediately
    if "error" in profile_result:
        status_map = {
            "User not found": 404,
            "Rate limited": 429,
            "GitHub API unreachable": 503,
        }
        # Default to 500 for unexpected errors
        status = status_map.get(profile_result["error"], 500)
        return jsonify(profile_result), status

    # ── Fetch repositories ──────────────────────────────────────────────────
    repos_result = fetch_repos(username, token)

    # Propagate repo-fetch errors; the profile was fine but repos failed
    if "error" in repos_result:
        status_map = {
            "Rate limited": 429,
            "GitHub API unreachable": 503,
        }
        status = status_map.get(repos_result["error"], 500)
        return jsonify(repos_result), status

    repos = repos_result.get("repos", [])

    # ── Run the analysis pipeline ───────────────────────────────────────────
    analysis = build_analysis(profile_result, repos)

    return jsonify(analysis), 200


# ══════════════════════════════════════════════════════════════════════════════
# REPORT PAGE  (server-side render, data re-fetched via JS on page load)
# ══════════════════════════════════════════════════════════════════════════════

@main.route("/report/<username>", methods=["GET"])
def report(username: str):
    """
    Serve the analysis report page for a given GitHub username.

    The page itself is a shell; the JavaScript in main.js calls POST /analyse
    on load to populate the data. This allows the URL to be shareable while
    keeping the API fetch client-side.

    Args:
        username (str): The GitHub username encoded in the URL path.

    Returns:
        Response: Rendered report.html template with username injected.
    """
    # Sanitise username slightly — only alphanumeric, hyphens allowed on GitHub
    safe_username = "".join(c for c in username if c.isalnum() or c in "-_")
    if not safe_username:
        abort(400)

    return render_template("report.html", username=safe_username)
