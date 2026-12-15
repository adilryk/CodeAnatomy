import pytest

from app.security.redact import redact, redact_text, shannon_entropy

# All secrets below are FAKE test values.
CASES = [
    ('key = "AKIAABCDEFGHIJKLMNOP"', "aws_access_key"),
    ("token: ghp_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789", "github_token"),
    ("x = 'xoxb-1234567890-abcdefghij'", "slack_token"),
    ("STRIPE = 'sk_live_abcdefghijklmnop1234'", "stripe_key"),
    ("k = 'AIzaSyA1234567890abcdefghijklmnopqrstuv'", "google_api_key"),
    ("OPENAI_API_KEY=sk-proj-abcdefghijklmnopqrstuvwxyz123456", "openai_key"),
    (
        "jwt = 'eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U'",
        "jwt",
    ),
    ("DATABASE_URL=postgres://admin:hunter2pass@db:5432/x", "url_credentials"),
    ('db_password = "s3cr3t-Pa55w0rd-xyz"', "secret"),
    ("API_SECRET=f8a9d7c6b5a4e3f2", "secret"),
]


@pytest.mark.parametrize(("line", "kind"), CASES)
def test_detects(line, kind):
    out = redact_text(line)
    assert f"[REDACTED:{kind}]" in out, out


@pytest.mark.parametrize(
    "line",
    [
        'password = request.form["password"]',
        "token = os.environ['GITHUB_TOKEN']",
        'API_KEY = "your-api-key-here"',
        "SECRET_KEY=${SECRET_KEY}",
        "def verify_password(password, salt):",
        'msg = "this is a perfectly normal sentence"',
    ],
)
def test_ignores_code_and_placeholders(line):
    assert redact_text(line) == line


def test_private_key_block_preserves_lines():
    text = (
        "a = 1\n-----BEGIN RSA PRIVATE KEY-----\nMIIEow\nAAAA\n-----END RSA PRIVATE KEY-----\nb = 2"
    )
    out = redact(text)
    assert out.text.count("\n") == text.count("\n")
    assert "MIIEow" not in out.text and out.text.startswith("a = 1") and out.text.endswith("b = 2")
    assert out.count == 1


def test_idempotent_and_line_preserving():
    src = "\n".join(line for line, _ in CASES)
    once = redact_text(src)
    assert redact_text(once) == once
    assert once.count("\n") == src.count("\n")


def test_high_entropy_near_keyword():
    line = 'auth_header = "Zm9vYmFyYmF6cXV4MTIzNDU2Nzg5MGFiY2RlZg=="'
    assert "[REDACTED" in redact_text(line)


def test_entropy():
    assert shannon_entropy("") == 0
    assert shannon_entropy("aaaa") == 0
    assert shannon_entropy("abcd") == 2


def test_fixture_secrets(repos_dir):
    text = (repos_dir / "mixed" / "config" / "settings.py").read_text()
    out = redact_text(text)
    for secret in ("AKIAABCDEFGHIJKLMNOP", "ghp_aBcDeF", "s3cr3t-Pa55w0rd"):
        assert secret not in out
