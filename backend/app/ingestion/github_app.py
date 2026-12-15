"""GitHub App auth for private repos: app JWT → short-lived installation token.

The App must only request `Contents: read` and `Metadata: read`. Tokens live in memory
for the duration of one job and are never persisted or logged.
"""

from __future__ import annotations

import time

import httpx
import jwt

from app.core.errors import AppError
from app.ingestion.github import API, RepoRef


def app_jwt(app_id: str, private_key_pem: str, now: int | None = None) -> str:
    issued = (now or int(time.time())) - 60
    payload = {"iat": issued, "exp": issued + 9 * 60, "iss": app_id}
    return jwt.encode(payload, private_key_pem.replace("\\n", "\n"), algorithm="RS256")


async def installation_token(
    http: httpx.AsyncClient, app_id: str, private_key_pem: str, repo: RepoRef
) -> str:
    if not app_id or not private_key_pem:
        raise AppError(
            "not_found", "Private repositories need the CodeAnatomy GitHub App configured."
        )
    token = app_jwt(app_id, private_key_pem)
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    r = await http.get(f"{API}/repos/{repo.full_name}/installation", headers=headers)
    if r.status_code == 404:
        raise AppError(
            "not_found",
            "CodeAnatomy isn't installed on this repository. Use 'Connect GitHub (read-only)'.",
            install_required=True,
        )
    r.raise_for_status()
    inst_id = r.json()["id"]
    t = await http.post(
        f"{API}/app/installations/{inst_id}/access_tokens",
        headers=headers,
        json={"repositories": [repo.name], "permissions": {"contents": "read", "metadata": "read"}},
    )
    t.raise_for_status()
    return str(t.json()["token"])
