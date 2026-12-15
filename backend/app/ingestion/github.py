"""GitHub fetcher: URL parsing, commit resolution, size-limited tarball download.

Public repos: unauthenticated (optionally GITHUB_TOKEN to lift rate limits).
Private repos: a short-lived GitHub App installation token (Contents: read) – see
``github_app.py``. Tokens are never logged.
"""

from __future__ import annotations

import re
import tempfile
from dataclasses import dataclass
from typing import IO

import httpx

from app.core.errors import AppError

_URL = re.compile(
    r"^(?:https?://)?(?:www\.)?github\.com/(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
    r"(?P<name>[A-Za-z0-9._-]{1,100}?)(?:\.git)?(?:/tree/(?P<ref>[^\s?#]+))?/?(?:[?#].*)?$"
)
API = "https://api.github.com"


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str
    ref: str | None = None

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.name}"


@dataclass(frozen=True)
class RepoInfo:
    owner: str
    name: str
    default_branch: str
    private: bool
    size_kb: int
    commit_sha: str


def parse_repo_url(url: str, ref: str | None = None) -> RepoRef:
    m = _URL.match(url.strip())
    if not m:
        raise AppError("invalid_request", "That doesn't look like a GitHub repository URL.")
    return RepoRef(m["owner"], m["name"], ref or m["ref"])


def _headers(token: str | None) -> dict[str, str]:
    h = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "CodeAnatomy",
    }
    if token:
        h["Authorization"] = f"Bearer {token}"
    return h


class GitHubClient:
    def __init__(self, http: httpx.AsyncClient, token: str | None = None) -> None:
        self._http = http
        self._token = token

    async def resolve(self, repo: RepoRef) -> RepoInfo:
        r = await self._http.get(f"{API}/repos/{repo.full_name}", headers=_headers(self._token))
        if r.status_code == 404:
            raise AppError(
                "not_found",
                "Repository not found. If it's private, connect GitHub (read-only) first.",
                private_possible=True,
            )
        if r.status_code in (403, 429):
            raise AppError(
                "rate_limited",
                "GitHub is rate-limiting us. Try again in a few minutes.",
                retry_after=60,
            )
        r.raise_for_status()
        meta = r.json()
        ref = repo.ref or meta["default_branch"]
        c = await self._http.get(
            f"{API}/repos/{repo.full_name}/commits/{ref}",
            headers={**_headers(self._token), "Accept": "application/vnd.github.sha"},
        )
        if c.status_code in (404, 422):
            raise AppError("not_found", f"Branch, tag or commit '{ref}' was not found.")
        c.raise_for_status()
        return RepoInfo(
            owner=meta["owner"]["login"],
            name=meta["name"],
            default_branch=meta["default_branch"],
            private=bool(meta.get("private")),
            size_kb=int(meta.get("size", 0)),
            commit_sha=c.text.strip(),
        )

    async def download_tarball(self, info: RepoInfo, max_bytes: int) -> tuple[IO[bytes], int]:
        """Stream the tarball into a spooled temp file, aborting past ``max_bytes``."""
        url = f"{API}/repos/{info.owner}/{info.name}/tarball/{info.commit_sha}"
        buf: IO[bytes] = tempfile.SpooledTemporaryFile(max_size=32 * 1024 * 1024)  # noqa: SIM115
        size = 0
        async with self._http.stream(
            "GET", url, headers=_headers(self._token), follow_redirects=True
        ) as resp:
            resp.raise_for_status()
            declared = int(resp.headers.get("content-length", "0") or 0)
            if declared > max_bytes:
                raise AppError("repo_too_large", _too_large(max_bytes))
            async for chunk in resp.aiter_bytes(1 << 16):
                size += len(chunk)
                if size > max_bytes:
                    buf.close()
                    raise AppError("repo_too_large", _too_large(max_bytes))
                buf.write(chunk)
        buf.seek(0)
        return buf, size


def _too_large(max_bytes: int) -> str:
    return f"This repository is larger than the {max_bytes // (1024 * 1024)} MB limit."
