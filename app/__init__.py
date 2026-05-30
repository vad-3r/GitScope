"""
GitHub Profile Analyser — Flask Application Factory
====================================================
This module initialises the Flask application using the factory pattern,
which enables environment-specific configuration and easier testing.
"""

import os
from flask import Flask
from dotenv import load_dotenv


def create_app() -> Flask:
    """
    Create and configure the Flask application instance.

    Uses the application factory pattern so that multiple instances can be
    created with different configurations (e.g., testing vs. production).

    Returns:
        Flask: A fully configured Flask application instance with all
               blueprints registered and environment variables loaded.
    """
    # ── Load environment variables from .env before anything else ──────────
    load_dotenv()

    # ── Initialise Flask, pointing to the correct template/static folders ──
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "templates"),
        static_folder=os.path.join(os.path.dirname(__file__), "..", "static"),
    )

    # ── Secret key is required for session management ──────────────────────
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-change-in-prod")

    # ── Optional: GitHub Personal Access Token for higher rate limits ───────
    # Without a token: 60 requests/hour. With: 5,000 requests/hour.
    app.config["GITHUB_TOKEN"] = os.getenv("GITHUB_TOKEN", "")

    # ── Register the main routes blueprint ─────────────────────────────────
    from app.routes import main  # import here to avoid circular imports
    app.register_blueprint(main)

    return app
