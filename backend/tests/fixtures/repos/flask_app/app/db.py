"""In-memory user store."""

_USERS = {}


class UserRepo:
    """Looks users up by name."""

    def find_user(self, username):
        return _USERS.get(username)

    def add_user(self, username, record):
        _USERS[username] = record


def init_db(app):
    """Seed the store with a demo user."""
    UserRepo().add_user("demo", {"salt": "s", "hash": app.config.get("DEMO_HASH", "")})
