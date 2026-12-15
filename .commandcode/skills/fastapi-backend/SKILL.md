---
name: fastapi-backend
description: Use when building CodeAnatomy backend pieces - FastAPI routers, SQLAlchemy models, Alembic migrations, arq jobs, SSE endpoints, error handling, config and backend tests.
---
# FastAPI backend

## Conventions
- Python 3.12, `uv`, Pydantic v2, SQLAlchemy 2 async (`asyncpg`/`psycopg`), Alembic. `mypy --strict`, `ruff`.
- Layers: `api/` (thin routers) → services (business logic) → `models/`. Schemas in `schemas/`, never return ORM objects.
- Config via `pydantic-settings` in `config.py`; every new env var goes in `.env.example`.
- Dependencies via `Depends` (db session, current user, rate limiter, budget). No module-level singletons holding state.
- Errors: RFC 7807 `application/problem+json` handler; codes from `API_SPEC.md`.

## Migrations
One migration per task. Autogenerate, then **review by hand** (indexes, `CREATE EXTENSION vector`, HNSW/GIN). Test `upgrade head` and `downgrade -1` in CI.

## Jobs (arq)
- `POST /repos` creates repo+snapshot, enqueues `index_snapshot(snapshot_id)`, returns 202.
- Idempotent on `(repo_id, commit_sha)`: reuse a `ready` snapshot.
- Update `snapshots.status` + progress at each stage; on failure store a safe error string (no secrets/paths).
- CPU-bound parsing runs in the worker process, never in the API event loop.

## SSE
`StreamingResponse(media_type="text/event-stream")`, heartbeat comment every 15 s, handle client disconnect (cancel graph), final `done` event with usage.

## Startup
Container entrypoint runs `alembic upgrade head` then starts uvicorn, so `docker compose up` needs no manual step. `/health` (liveness) and `/health/ready` (db+redis).

## Tests
`httpx.AsyncClient` + Testcontainers Postgres/Redis; mock LLM; contract test that OpenAPI matches `docs/API_SPEC.md`. Coverage ≥ 80%.
