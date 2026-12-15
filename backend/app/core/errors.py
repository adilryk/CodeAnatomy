"""RFC 7807 problem+json errors with the codes from docs/API_SPEC.md."""

from __future__ import annotations

from typing import Any, Literal

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger

ErrorCode = Literal[
    "repo_too_large",
    "rate_limited",
    "budget_exceeded",
    "unsupported_language",
    "index_in_progress",
    "not_found",
    "invalid_request",
    "service_disabled",
    "upstream_error",
    "internal_error",
]

_STATUS: dict[str, int] = {
    "repo_too_large": 413,
    "rate_limited": 429,
    "budget_exceeded": 402,
    "unsupported_language": 422,
    "index_in_progress": 409,
    "not_found": 404,
    "invalid_request": 400,
    "service_disabled": 503,
    "upstream_error": 502,
    "internal_error": 500,
}

log = get_logger(__name__)


class AppError(Exception):
    """Domain error rendered as problem+json. `detail` must be safe to show users."""

    def __init__(self, code: ErrorCode, detail: str, **extra: Any) -> None:
        super().__init__(detail)
        self.code: ErrorCode = code
        self.detail = detail
        self.extra = extra

    @property
    def status(self) -> int:
        return _STATUS[self.code]


def problem(status: int, code: str, detail: str, **extra: Any) -> JSONResponse:
    body: dict[str, Any] = {
        "type": f"https://codeviva.dev/errors/{code}",
        "title": code.replace("_", " ").capitalize(),
        "status": status,
        "code": code,
        "detail": detail,
        **extra,
    }
    headers = {}
    if "retry_after" in extra:
        headers["Retry-After"] = str(extra["retry_after"])
    return JSONResponse(
        body, status_code=status, media_type="application/problem+json", headers=headers
    )


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return problem(exc.status, exc.code, exc.detail, **exc.extra)

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = "not_found" if exc.status_code == 404 else "invalid_request"
        return problem(exc.status_code, code, str(exc.detail))

    @app.exception_handler(RequestValidationError)
    async def _validation(_: Request, exc: RequestValidationError) -> JSONResponse:
        msgs = "; ".join(str(e.get("msg", "")) for e in exc.errors()[:3])
        return problem(422, "invalid_request", msgs or "Invalid request")

    @app.exception_handler(Exception)
    async def _unhandled(_: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled_error", error_type=type(exc).__name__)
        return problem(500, "internal_error", "Something went wrong. Please try again.")
