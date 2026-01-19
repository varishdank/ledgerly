# Ledgerly — Expense Tracker Platform

A portfolio-grade personal finance app: record income and expenses, plan monthly budgets,
track savings goals, and understand spending through a fast, accessible dashboard.

**Stack:** Angular · TypeScript · Python · FastAPI · Pydantic · PostgreSQL · Docker Compose · JWT

> Status: Phase 2 (ledger) complete — accounts, categories, tags, transactions,
> filtering, and the analytics dashboard are live. Monthly budgets, savings goals,
> and CSV import/export land in Phase 3. See `docs/specs/04-roadmap.md`.

---

## Quick start

```bash
docker compose up --build
```

| Service | URL |
|---|---|
| App | http://localhost:8080 |
| API docs | http://localhost:8000/api/v1/docs |
| Health | http://localhost:8000/health/ready |

Demo account (seeded on first boot):

```
demo@ledgerly.app
DemoPass123!
```

Or create your own account at `/register`.

### What you can do

- **Overview** — monthly KPIs (income, spending, net, savings rate) with
  month-over-month deltas, a 12-month cash-flow chart, and a category breakdown.
- **Transactions** — search, filter by month, kind, account, category, tag, or
  amount; group by day with running nets; create, edit, soft-delete with **Undo**.
- **Accounts** — derived balances, opening balances, archive/restore, colour coding.
- **Categories & tags** — seeded defaults plus your own, archive-only categories,
  and cross-cutting tags that detach cleanly when deleted.

> Requires Docker Desktop (or Docker Engine + Compose v2). First build takes a few minutes.

### Common commands

```bash
docker compose down            # stop
docker compose down -v         # stop and delete the database volume
docker compose logs -f api web # tail logs
docker compose exec api alembic upgrade head
```

On Windows PowerShell the same commands work; `Makefile` targets are available in Git Bash/WSL.

---

## Architecture

```
Browser ──▶ web (nginx: Angular SPA + /api proxy) ──▶ api (FastAPI) ──▶ db (PostgreSQL)
```

- **Single origin** in Compose: the SPA and API share `http://localhost:8080`, so the
  refresh cookie is first-party and CORS is unnecessary in production.
- **Money** is stored as integer minor units (`BIGINT`), never floating point.
- **Tenant isolation** is structural: every owned row carries `user_id`, composite
  foreign keys prevent cross-user references, and the API returns `404` (not `403`)
  for another user's IDs.
- **Auth**: 15-minute access JWT held in memory + rotating HttpOnly refresh token with
  family tracking, reuse detection, and a short multi-tab grace window.
- **API layering**: routers → services → repositories → SQLAlchemy models, with Pydantic
  schemas at the boundary and Alembic migrations for the schema.

Design documents live in `docs/specs/` (SRS, database design, API architecture, roadmap).

---

## Local development (without rebuilding containers)

```bash
# 1. infrastructure only
docker compose up -d db

# 2. API (Python 3.12, uv)
cd backend
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload --port 8000

# 3. SPA (Node 22+)
cd frontend
npm install
npm start          # http://localhost:4200, proxies /api to :8000
```

Environment variables are documented in `.env.example`.

---

## Tests

```bash
# backend: unit + integration (uses a disposable ledgerly_test database)
cd backend && uv run pytest

# frontend unit
cd frontend && npm run test -- --watch=false

# end-to-end (once Playwright specs land)
cd frontend && npx playwright test
```

---

## Project structure

```
backend/   FastAPI app, Alembic migrations, seed data, tests
frontend/  Angular app (standalone, signals), design system, Playwright specs
docs/      Specs, ADRs, screenshots, sample import files
```

---

## Security notes

- Refresh tokens are stored only as SHA-256 hashes; the raw value exists solely in the cookie.
- Access tokens live in memory in the SPA — never `localStorage`.
- Cookies are `HttpOnly`, `SameSite=Lax`, `Secure` outside development, scoped to `/api/v1/auth`.
- Login/register are rate limited; validation errors never leak internal details.
- No third-party analytics, fonts, or CDNs.

---

## License

MIT
