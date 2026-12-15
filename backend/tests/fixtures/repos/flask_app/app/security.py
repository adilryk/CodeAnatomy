"""Password hashing helpers."""
import hashlib
import hmac


def hash_password(password, salt):
    """Return a salted SHA-256 hash."""
    return hashlib.sha256((salt + password).encode()).hexdigest()


def verify_password(password, salt, expected):
    """Constant-time comparison of a password against a stored hash."""
    return hmac.compare_digest(hash_password(password, salt), expected)
