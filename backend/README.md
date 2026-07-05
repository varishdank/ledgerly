# Ledgerly API

FastAPI service for the Ledgerly personal finance platform.

- Layering: routers → services → repositories → SQLAlchemy models
- Auth: 15-minute access JWT + rotating refresh tokens in an HttpOnly cookie
- Migrations: Alembic (`alembic upgrade head`)
- Tests: `uv run pytest` (requires PostgreSQL on `localhost:5432`)

Configuration is environment-driven; see `../.env.example`.
