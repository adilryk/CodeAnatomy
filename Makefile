.PHONY: setup dev test lint eval migrate
setup:
	cd backend && uv sync
	cd frontend && pnpm install
	pre-commit install
dev:
	docker compose up
test:
	cd backend && uv run pytest
	cd frontend && pnpm test
lint:
	cd backend && uv run ruff check . && uv run mypy --strict app
	cd frontend && pnpm lint && pnpm tsc --noEmit
eval:
	cd backend && uv run python ../scripts/eval.py
migrate:
	cd backend && uv run alembic upgrade head
