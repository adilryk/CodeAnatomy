"""Business logic for authentication."""
import secrets

from .base import BaseService
from .db import UserRepo
from .security import verify_password as check_pw


class AuthService(BaseService):
    """Authenticates users and issues session tokens."""

    def __init__(self, repo=None):
        super().__init__()
        self.repo = repo or UserRepo()

    def login(self, username, password):
        """Return a token if the credentials are valid, else None."""
        user = self.repo.find_user(username)
        if user is None:
            self.log("unknown user")
            return None
        if not check_pw(password, user["salt"], user["hash"]):
            return None
        return self._issue_token(user)

    def _issue_token(self, user):
        return secrets.token_hex(16)
