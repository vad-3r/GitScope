"""
run.py — Development entry point for GitScope.

Usage:
    python run.py
    -- or --
    flask run

The app factory pattern means we import create_app here rather than at
module level, which keeps configuration flexible and test-friendly.
"""

from app import create_app

app = create_app()

if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=8080)  # Changed to port 8080
