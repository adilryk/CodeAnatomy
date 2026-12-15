---
name: docker-ci-release
description: Use when writing Dockerfiles, docker-compose, Makefile targets, pre-commit, GitHub Actions workflows, dependency scanning or release automation for CodeAnatomy.
---
# Docker, CI & release

## Docker
- Multi-stage, slim bases, non-root user, `HEALTHCHECK`, `.dockerignore`. Pin base image versions.
- `docker-compose.yml`: `pgvector/pgvector:pg16` (healthcheck `pg_isready`), `redis:7`, `api`, `worker`, `web`; `depends_on: condition: service_healthy`; named volumes; env from `.env`.
- API entrypoint: `alembic upgrade head && uvicorn ...`. Goal: fresh clone → `cp .env.example .env` → `docker compose up` → app at :3000 with no other steps.
- Verify with a clean-clone test before closing T-004 and T-084.

## Pre-commit (`.pre-commit-config.yaml`)
ruff (lint+format), mypy, eslint, prettier, `gitleaks`, `detect-private-key`, `check-added-large-files`, trailing-whitespace, conventional-commit msg check.

## GitHub Actions
- `ci.yml`: jobs `backend` (uv cache, ruff, mypy, pytest+coverage), `frontend` (pnpm cache, lint, tsc, vitest, build), `e2e` (compose up, Playwright). Concurrency group cancels stale runs; least-privilege `permissions:`.
- `security.yml`: gitleaks (full history), pip-audit, pnpm audit, Trivy image scan, CodeQL; weekly schedule.
- `release.yml`: on tag `v*` build and push images to GHCR (`docker/build-push-action`), create GitHub Release from CHANGELOG.
- `dependabot.yml`: pip, npm, docker, actions — weekly.
Pin third-party actions to a version or SHA.

## Makefile
Keep targets in `AGENTS.md` working: `setup dev test lint eval migrate`. Add `make clean`, `make seed-demo`.
