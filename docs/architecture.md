# Ledgerly architecture

Ledgerly is a single-origin web app: an Angular SPA served by nginx, a FastAPI API, and
PostgreSQL. In Compose, the browser only ever talks to `web` (port 8080); nginx proxies
`/api/` to `api:8000`, so the refresh cookie is first-party and CORS never applies in the
deployed topology.

```text
Browser ──▶ web (nginx + Angular) ──▶ api (FastAPI) ──▶ db (PostgreSQL 16)
                                      │
                                      └─ Alembic migrations on boot, demo seed when enabled
```

## Backend layering

```
api/v1/*  (routers: HTTP in/out, status codes)
   │
services/* (business rules, validation, derived values)
   │
repositories/* (tenant-scoped SQLAlchemy queries)
   │
models/* (SQLAlchemy 2.0 mapped classes, composite FKs)
```

- **Tenant isolation is structural.** Every owned table carries `user_id`; composite
  foreign keys such as `(account_id, user_id) → accounts(id, user_id)` make cross-user
  references impossible at the database level. Services additionally scope every query by
  `user_id` and return `404` (never `403`) for another user's IDs.
- **Money is integer minor units** (`BIGINT`). No floats anywhere in persistence; ratios
  (shares, savings rate, goal progress) are computed at read time and rounded deliberately.
- **Balances and goal status are derived**, never stored: account balance is opening
  balance plus signed transaction sum; a goal is `achieved` when contributions ≥ target.
- **Time is computed in the user's timezone** on the server (`zoneinfo`); dates are stored
  as `DATE`, periods are half-open `[from, to)`.
- **Auth**: 15-minute access JWT in memory on the client; rotating refresh token in an
  HttpOnly cookie with family tracking, reuse detection, and a 10-second grace window for
  multi-tab races. Passwords use Argon2id; refresh tokens are stored as SHA-256 hashes.
- **CSV**: a single parser module handles encoding/delimiter detection and the supported
  convention matrix (signed, debit/credit, negative-is-expense; dot/comma decimals;
  six date formats). Imports dedupe via a SHA-256 fingerprint over
  account + date + amount + normalized description, backstopped by a partial unique index.
  Export streams filtered rows with BOM + CRLF and spreadsheet-injection escaping.

## Frontend

- Angular standalone components with signals and zoneless change detection; lazy routes
  per feature (`features/`), shared design tokens via CSS custom properties + Tailwind 4.
- `core/finance-api.ts` is the single typed API client; `core/auth/auth-store.ts` owns the
  session with a single-flight refresh queue.
- Charts use Chart.js via ng2-charts, themed from CSS variables so light/dark stay in sync;
  every chart has a data-table alternative.
- Quality gates: Prettier, ESLint (angular-eslint recommended TS rules), `tsc --noEmit`,
  Vitest unit tests, Playwright E2E (including axe scans) against the Compose stack.

## Quality gates (CI)

- Backend: ruff check/format, mypy, pytest against a real Postgres service, scoped
  coverage gate (`app/services` + `app/repositories`, fail under 60% — ratcheting toward
  the SRS target of 85%), Alembic upgrade + `alembic check`, and an OpenAPI drift check
  (`scripts/export_openapi.py` output must match the committed `backend/openapi.json`).
- Frontend: format check, lint, typecheck, unit tests, production build.
- E2E: builds the Compose stack, waits for health, runs Playwright (features + axe),
  uploads reports on failure.
- Containers: `docker compose build` must pass.

## Known trade-offs / gaps

- Backend coverage on `services/` + `repositories/` is ~91% statement
  coverage (gate: 85%). Measuring it correctly matters: SQLAlchemy async
  runs sync DB code in greenlets, which the default C tracer misses —
  `core = "sysmon"` in `pyproject.toml` follows greenlets; without it
  coverage under-reports by ~30 points.
- ESLint covers TypeScript sources and Angular templates (recommended +
  accessibility template rules; `no-call-expression` is off because
  formatting helpers are called from templates by design).
- One base currency per account/user (no FX), no transfers, no recurrence in v1 — see
  the post-v1 backlog in `docs/specs/04-roadmap.md`.
- Rate limiting is in-process; a multi-replica deployment would move it to Redis.

## Further reading

- `docs/specs/01-srs.md` — requirements
- `docs/specs/02-database-design.md` — schema and DDL
- `docs/specs/03-api-architecture.md` — API contracts
- `docs/specs/04-roadmap.md` — delivery plan
- `docs/adr/` — architecture decision records
