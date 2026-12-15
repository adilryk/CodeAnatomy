"""HTTP routes for login."""
from flask import jsonify, request, session

from .services import AuthService


def register_routes(app):
    """Attach auth routes to the app."""

    @app.route("/login", methods=["POST"])
    def login():
        data = request.get_json() or {}
        token = AuthService().login(data.get("username"), data.get("password"))
        if token is None:
            return jsonify(error="invalid credentials"), 401
        session["token"] = token
        return jsonify(token=token)

    return app
