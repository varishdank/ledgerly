# Convenience targets for macOS/Linux/Git Bash.
# On Windows PowerShell, the equivalent `docker compose ...` commands in README.md work too.

.PHONY: up down reset logs ps build migrate revision seed test-api test-web e2e lint fmt openapi

up:
	docker compose up --build

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f api web

ps:
	docker compose ps

build:
	docker compose build

migrate:
	docker compose exec api alembic upgrade head

revision:
	docker compose exec api alembic revision --autogenerate -m "$(m)"

seed:
	docker compose exec api python -m app.seed --reset

test-api:
	docker compose exec api pytest

test-web:
	cd frontend && npm run test -- --watch=false

e2e:
	cd frontend && npx playwright test

lint:
	cd backend && uv run ruff check . && uv run ruff format --check .
	cd frontend && npm run lint

fmt:
	cd backend && uv run ruff format .
	cd frontend && npm run format

openapi:
	docker compose exec api python scripts/export_openapi.py
