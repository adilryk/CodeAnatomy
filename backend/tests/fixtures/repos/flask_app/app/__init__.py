"""Application factory."""
from flask import Flask

from .db import init_db
from .auth import register_routes


def create_app(config=None):
    """Create and configure the Flask app."""
    app = Flask(__name__)
    app.config.update(config or {})
    init_db(app)
    register_routes(app)
    return app
