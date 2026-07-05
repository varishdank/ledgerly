# Ledgerly — Personal Finance Platform

[![CI](https://github.com/varishdank/ledgerly/actions/workflows/ci.yml/badge.svg)](https://github.com/varishdank/ledgerly/actions/workflows/ci.yml)

A portfolio-grade personal finance app: record income and expenses, plan monthly budgets,
track savings goals, and understand spending through a fast, accessible dashboard.

**Stack:** Angular · TypeScript · Python · FastAPI · Pydantic · PostgreSQL · Docker Compose · JWT

> Status: v1 feature-complete — accounts, transactions, dashboard + analytics,
> budgets, goals, and CSV import/export are live, with E2E and axe accessibility
> scans in CI. See `docs/specs/04-roadmap.md` and `docs/architecture.md`.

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

Demo account (seeded on first boot, GBP · Europe/London):

```
demo@ledgerly.app
DemoPass123!
```

Or create your own account at `/register`.

The demo workspace is generated procedurally with a year of history
(ending today), an overspent Dining budget, two savings goals with monthly
contribution suggestions, three saved analytics presets, and one committed
CSV import batch. Reseed it any time with
`docker compose exec api python -m app.seed --reset`
(or try the import wizard with `docs/demo/sample-bank.csv`).

![Dashboard](docs/screenshots/dashboard.png)

| Budgets | Goals |
|---|---|
| ![Budgets](docs/screenshots/budgets.png) | ![Goals](docs/screenshots/goals.png) |

| Analytics | CSV import |
|---|---|
| ![Analytics](docs/screenshots/analytics.png) | ![Import](docs/screenshots/import.png) |

Dark mode included, following your system preference or the toggle in the sidebar:

![Dashboard (dark mode)](docs/screenshots/dashboard-dark.png)

### What you can do

- **Overview** — monthly KPIs (income, spending, net, savings rate) with
  month-over-month deltas, a daily cumulative spending-trend chart (this month
  vs last), insights and 12-month averages, account balances, and a
  "Where it went" doughnut with the month's total in the centre.
- **Transactions** — search, filter by month, kind, account, category, tag, or
  amount; group by day with running nets; create, edit, soft-delete with **Undo**;
  `N` opens quick-add and `/` focuses search.
- **Accounts** — derived balances (credit cards show what you *Owed*), opening
  balances, archive/restore, colour coding.
- **Categories & tags** — seeded defaults plus your own, archive-only categories,
  drag-to-reorder with the grip handle, and cross-cutting tags that detach
  cleanly when deleted.
- **Analytics** — arbitrary ranges and presets (this month → last 12 months,
  year to date, custom) with account/category/kind/tag/search filters, summary
  tiles, a zero-filled monthly series, a kind-aware category doughnut and
  sortable comparison table, top transactions, and insights. Filters live in
  the URL, and combinations can be saved as named presets.
- **Budgets** — per-category monthly limits with live spend, overspend flags,
  and suggestions from your trailing three-month average.
- **Goals** — savings goals with a progress ring, pace against the deadline,
  suggested weekly/monthly contributions with due prompts (one-click add or
  snooze), and a full contribution log.
- **CSV import/export** — an import wizard (encoding/delimiter detection,
  column mapping incl. debit/credit and decimal commas, preview with
  duplicate detection, commit/undo) and filtered, Excel-friendly export.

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

# frontend lint + types
cd frontend && npm run lint && npm run typecheck

# end-to-end (Playwright against the Compose stack)
docker compose up --build -d
cd frontend && npm run e2e:install && npm run test:e2e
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
