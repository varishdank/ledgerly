# Development Roadmap — Ledgerly Personal Finance Platform

| | |
|---|---|
| **Document** | 04 — Delivery plan, repository architecture, quality gates |
| **Baseline** | SRS 1.0, DB design 1.0, API 1.0 |
| **Companion docs** | `01-srs.md`, `02-database-design.md`, `03-api-architecture.md` |

---

## 1. Delivery principles

1. **Vertical slices.** Every phase after foundations ends with a working UI path, an API contract, and tests — never a half-finished backend waiting for a frontend.
2. **Spec before code.** A change that alters behavior updates the SRS/API docs in the same pull request. Decisions with trade-offs become ADRs.
3. **Small pull requests.** Target ≤ 400 changed lines; one concern per PR; conventional commit messages (`feat(transactions): add soft delete`).
4. **Tests are part of the feature.** A story is not done until its acceptance criterion has an automated test at the cheapest reliable layer.
5. **Demo is a feature.** Seed data, empty states, and README instructions are built alongside functionality, not bolted on at the end.
6. **One command.** `docker compose up --build` must always work on `main` from a clean clone.

---

## 2. Repository layout

```
ledgerly/
├─ backend/
│  ├─ app/
│  │  ├─ main.py                 # FastAPI factory, middleware, exception handlers
│  │  ├─ core/                   # config, security, time, errors, logging, rate_limit
│  │  ├─ api/v1/                 # routers: auth, users, accounts, categories, tags,
│  │  │                          #          transactions, analytics, budgets, goals,
│  │  │                          #          imports, exports
│  │  ├─ schemas/                # Pydantic request/response models
│  │  ├─ services/               # business rules, transactions, period math
│  │  ├─ repositories/           # tenant-scoped SQL
│  │  ├─ models/                 # SQLAlchemy 2.0 ORM
│  │  └─ seed/                   # default categories, demo workspace generator
│  ├─ alembic/                   # env.py + versions/
│  ├─ tests/
│  │  ├─ unit/                   # pure logic: periods, money, CSV parsing, pacing
│  │  ├─ integration/            # API + real Postgres
│  │  └─ fixtures/               # CSV encodings, auth helpers, factories
│  ├─ pyproject.toml             # uv-managed dependencies, ruff, mypy, pytest config
│  ├─ scripts/export_openapi.py
│  └─ Dockerfile
├─ frontend/
│  ├─ src/app/
│  │  ├─ core/                   # auth store, interceptors, guards, api client, theme
│  │  ├─ shared/                 # UI kit, charts, pipes, directives
│  │  ├─ features/               # auth, dashboard, transactions, analytics,
│  │  │                          # budgets, goals, settings, import
│  │  └─ app.routes.ts
│  ├─ e2e/                       # Playwright specs + fixtures
│  ├─ public/
│  ├─ tailwind.config.ts         # tokens → Tailwind theme
│  ├─ Dockerfile                 # node build → nginx
│  └─ nginx.conf
├─ docs/
│  ├─ adr/                       # 0001-… decisions
│  ├─ api/openapi.json           # generated, drift-checked
│  ├─ screenshots/
│  ├─ demo/sample-bank.csv
│  └─ architecture.md
├─ .github/workflows/ci.yml
├─ docker-compose.yml
├─ .env.example
├─ Makefile                      # convenience for macOS/Linux/Git Bash
└─ README.md
```

### 2.1 Tooling

| Area | Choice | Rationale |
|---|---|---|
| Python deps | **uv** + `pyproject.toml` + lockfile | Fast, reproducible, modern; single tool for venv and lock |
| API framework | FastAPI + Uvicorn (Gunicorn workers in prod image optional) | Mandated; typed, async, OpenAPI-native |
| ORM / migrations | SQLAlchemy 2.0 async + asyncpg + Alembic | Explicit queries, async I/O, reliable migrations |
| Validation | Pydantic v2 (+ `pydantic-settings`) | Mandated; fast, strict, good errors |
| Auth | PyJWT (HS256), argon2-cffi | Small, auditable primitives |
| Lint / types | ruff (lint + format), mypy (strict app code) | One fast toolchain, real type safety |
| Tests | pytest, pytest-asyncio, httpx | Standard, async-native |
| Logging | structlog (JSON renderer) | Structured logs with request context |
| Frontend | Angular (current stable) standalone + signals, TypeScript strict | Mandated; modern idioms |
| Styling | Tailwind CSS + CSS custom properties + Angular CDK | Custom look, accessible behavior reuse |
| Charts | Chart.js 4 via ng2-charts wrapper | Small, typed, easy token theming |
| Unit tests (web) | Vitest (Angular's supported runner) | Fast, ESM-native |
| E2E | Playwright | Reliable, trace viewer, CI-friendly |
| Lint / format (web) | ESLint + Prettier | Consistency |

Versions are pinned in lockfiles and the Dockerfiles; a monthly dependency review is part of maintenance. Angular and Tailwind are pinned to the current stable major at Phase 0 and only upgraded deliberately with a green CI.

---

## 3. Runtime topology

```mermaid
flowchart LR
    R[Reviewer browser] -->|:8080| N[web: nginx + Angular]
    N -->|/api proxy| A[api: FastAPI]
    A -->|asyncpg| D[(db: PostgreSQL 16)]
    V[(pgdata volume)] --- D
```

### 3.1 Compose services

| Service | Image | Ports | Healthcheck | Depends on |
|---|---|---|---|---|
| `db` | `postgres:16-alpine` | 5432 (dev profile) | `pg_isready -U $POSTGRES_USER` | — |
| `api` | built from `backend/Dockerfile` | 8000 (dev profile) | HTTP `GET /health/ready` | `db: service_healthy` |
| `web` | built from `frontend/Dockerfile` (nginx) | `8080:80` | HTTP `GET /` | `api: service_healthy` |

- API startup runs `alembic upgrade head`, then optionally seeds the demo workspace when `DEMO_SEED=true` **and** the database has no users. Seeding is idempotent.
- The web image runs nginx as an unprivileged user listening on port 80 inside the container, published on host port 8080 to avoid privileged-port conflicts on Windows.
- Named volume `pgdata`; `docker compose down -v` is the documented full reset.
- No source bind-mounts in the default profile; `docker-compose.override.yml` adds hot reload for `api` (uvicorn `--reload`, source volume) and the Angular dev server is run natively or via an optional `web-dev` profile.

### 3.2 Environment variables (`.env.example`)

| Variable | Default | Notes |
|---|---|---|
| `ENVIRONMENT` | `development` | `development` \| `test` \| `production` |
| `LOG_LEVEL` | `info` | |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `ledgerly` / dev-only value / `ledgerly` | Compose-injected |
| `DATABASE_URL` | `postgresql+asyncpg://…@db:5432/ledgerly` | |
| `JWT_SECRET` | *(required)* | ≥ 32 bytes; startup fails if weak/missing |
| `JWT_ISSUER` / `JWT_AUDIENCE` | `ledgerly-api` / `ledgerly-web` | |
| `ACCESS_TOKEN_TTL_MINUTES` | `15` | |
| `REFRESH_TOKEN_TTL_DAYS` | `7` | |
| `REFRESH_FAMILY_TTL_DAYS` | `30` | |
| `COOKIE_SECURE` | `false` | `true` in production |
| `COOKIE_NAME` | `refresh_token` | `__Secure-` prefix applied automatically in production |
| `CORS_ORIGINS` | `http://localhost:4200` | Empty in same-origin production |
| `DEMO_SEED` | `true` | Seeds demo workspace on empty DB |
| `DEMO_EMAIL` / `DEMO_PASSWORD` | `demo@ledgerly.app` / `DemoPass123!` | Documented in README |
| `MAX_UPLOAD_MB` | `5` | |
| `MAX_IMPORT_ROWS` | `20000` | |
| `TIMEZONE_DEFAULT` | `UTC` | Fallback when the browser sends none |
| `SWAGGER_ENABLED` | `true` | Forced off in production |

`.env` is gitignored; the example file contains no real secrets. Production requires `COOKIE_SECURE=true`, a `JWT_SECRET` of at least 32 bytes (64 recommended), and `SWAGGER_ENABLED=false`.

### 3.3 Commands

| Task | Command |
|---|---|
| Start everything | `docker compose up --build` → http://localhost:8080 |
| Stop | `docker compose down` |
| Full reset (incl. data) | `docker compose down -v` |
| Logs | `docker compose logs -f api web` |
| Migrations | `docker compose exec api alembic upgrade head` |
| New migration | `docker compose exec api alembic revision --autogenerate -m "…"` |
| Reseed demo | `docker compose exec api python -m app.seed --reset` |
| Backend tests | `docker compose run --rm api pytest` |
| Frontend unit | `cd frontend && npm run test` |
| E2E | `cd frontend && npx playwright test` |
| Export OpenAPI | `docker compose exec api python scripts/export_openapi.py` |

A `Makefile` wraps these for macOS/Linux/Git Bash; the README also lists plain `docker compose` commands because the primary development environment is Windows/PowerShell.

---

## 4. Phases

Estimates assume one experienced full-stack developer working solo, 5–6 productive hours per day. Total ≈ **29 working days (about 6 weeks)**, including a 3-day contingency inside Phases 7–8.

### Phase 0 — Foundations (2 days)

**Scope**
- `git init`, repo skeleton, `.gitignore`, `.editorconfig`, license, README outline.
- Backend scaffold: FastAPI app factory, settings, health endpoints, error envelope, structlog, Dockerfile (multi-stage, non-root).
- Frontend scaffold: Angular workspace, strict TS, Tailwind, design tokens, app shell with sidebar/topbar, placeholder routes, lint/format, Dockerfile + nginx config.
- Compose with `db` + `api` + `web`, healthchecks, `.env.example`.
- CI skeleton: backend lint/type/test, frontend lint/type/test/build, compose build.
- ADRs 0001–0005; `docs/architecture.md` stub; OpenAPI export script.

**Exit criteria:** `docker compose up --build` serves the Angular shell through nginx at `:8080`; `/health/ready` is green; CI passes on the first PR.

### Phase 1 — Identity and sessions (3 days)

**Scope**
- `users`, `refresh_tokens` tables + initial Alembic migration; Argon2id; JWT issuance/verification.
- Register/login/refresh/logout/logout-all, profile read/update, password change, account deletion.
- Refresh rotation with family tracking, reuse detection, 10-second grace, Origin check, rate limits.
- Default category seeding in the registration transaction.
- Angular: auth store (signals), token interceptor, single-flight refresh queue, functional guards, auth shell (login/register), redirect-back behavior, theme bootstrap.
- Tests: unit (password policy, token claims, period/time helpers as they appear), integration (auth happy paths, reuse, grace, tenant isolation baseline), first Playwright spec (register → logout → login).

**Exit criteria:** a user can register, refresh silently for 15+ minutes, log out, and log back in; replaying a rotated refresh token in a test revokes the family.

### Phase 2 — Accounts, categories, tags, settings (3 days)

**Scope**
- Accounts + categories + tags CRUD, archive/unarchive, computed balances, currency lock.
- Settings UI: profile, security, accounts, categories, appearance (light/dark/system).
- Shared UI kit v1: button, input, select, combobox, dialog, drawer, toast, badge, skeleton, empty state.
- Tests: balance math, archive rules, currency lock, category uniqueness, tag limits; Playwright: create account + category, toggle theme.

**Exit criteria:** dashboard shell shows real account balances; settings management is fully keyboard-usable.

### Phase 3 — Transactions (4 days)

**Scope**
- Transactions table + tag join; create/read/update/soft-delete/restore; filters, sorting, pagination, filtered totals.
- Transaction list (month grouping, totals bar, filters), quick-add drawer, detail/edit, delete with undo toast, tag chips with autocomplete.
- Frontend list state in URL; skeleton/empty/error states; `N` shortcut.
- Tests: validation matrix, future-date rule, filter combinations, totals independence from pagination, tenant 404s, delete/restore idempotency; Playwright: add → edit → delete → undo.

**Exit criteria:** everyday data entry is fast and safe; the transaction list is the most-tested screen in the app.

### Phase 4 — Dashboard and analytics (4 days)

**Scope**
- `TimeService` month/range math in user tz (DST-safe), delta calculations with null baselines.
- `GET /analytics/dashboard` and `GET /analytics/report` with shared filter parsing.
- CSV export endpoint (filtered, streaming, injection-safe).
- UI: KPI cards, cash-flow chart, category donut + ranked list, drill-down links, analytics filter bar with presets, summary tiles, comparison table, URL state, chart data-table fallbacks, chart theme service.
- Query-count tests (no N+1), `EXPLAIN` review for the three heaviest queries, 10 000-row seed benchmark.
- Tests: period boundaries (UTC±, DST, month ends), zero-fill, share rounding, delta null-safety, export escaping; Playwright: dashboard renders, filter → export.

**Exit criteria:** dashboard and analytics reconcile to the cent with the transaction totals; charts are themed in both color schemes.

### Phase 5 — Budgets and goals (3 days)

**Scope**
- Budget upsert/delete/list with progress; suggestions from trailing 3-month average.
- Goals CRUD, contributions, derived status, pacing; archive rules.
- UI: budgets page with inline limit editing, month stepper, overspend treatment; goals grid + detail drawer with contribution history and pace badge.
- Tests: month-boundary spend attribution, deletion exclusion, negative remaining, suggestion math, pacing edge cases (no deadline, past deadline, achieved); Playwright: set budget → see overspend; create goal → contribute → delete contribution.

**Exit criteria:** budget and goal numbers survive a soft-delete and a month-boundary test suite.

### Phase 6 — CSV import (4 days)

**Scope**
- Upload/analyze (encoding, delimiter, header detection), mapping validation, row normalization, fingerprint dedupe, commit, undo, history, audit rows.
- Import wizard UI: stepper, mapping controls (including debit/credit and date formats), 20-row preview with errors and duplicates, commit summary, history table with undo.
- Fixtures: UTF-8/BOM, UTF-16, cp1252, comma/semicolon/tab, MM/DD/YYYY vs YYYY-MM-DD, dot vs comma decimals, signed vs debit/credit, duplicate file, malformed rows.
- Tests: parser units per fixture, API integration for analyze→map→commit→re-commit→undo→re-import, Playwright happy path.

**Exit criteria:** a real bank export imports with zero manual DB intervention, re-importing it reports only duplicates, and undo leaves analytics consistent.

### Phase 7 — Product polish and accessibility (3 days)

**Scope**
- Empty/loading/error states for every screen; microcopy pass; number/date formatting audit.
- Dark mode contrast audit; chart palette validation; reduced-motion support.
- Responsive pass at 360/768/1280/1440; stacked tables on mobile; bottom navigation.
- Accessibility: axe scans, focus order, focus traps, keyboard walkthrough, live regions for toasts, data-table alternatives for charts.
- Toast/destructive-confirmation consistency; form error summaries.
- Lighthouse pass; bundle budget check.

**Exit criteria:** axe reports zero critical/serious issues on the five primary screens; a keyboard-only reviewer can complete every core flow.

### Phase 8 — Hardening and delivery (3 days)

**Scope**
- Security review against the SRS §9.1 checklist: headers, CORS, rate limits, cookie flags, 404-not-403, CSV injection, log redaction.
- Performance: index review, slow-query log check, pagination at 10 000 rows, Lighthouse ≥ 90.
- Deterministic demo seed (14 months, 4 accounts, budgets, goals, an import batch) and `--reset`.
- README final: pitch, screenshots (light/dark), architecture diagram, quick start, demo credentials, test commands, trade-offs, roadmap.
- `docs/demo/sample-bank.csv` aligned with the import wizard; 60–90 s screen recording.
- Fresh-clone smoke test in a clean Docker state; tag `v1.0.0`.

**Exit criteria:** the SRS §10 release checklist is fully green.

---

## 5. Schedule and dependencies

| Phase | Days | Cumulative | Depends on | Parallelizable with |
|---|---|---|---|---|
| P0 Foundations | 2 | 2 | — | — |
| P1 Identity | 3 | 5 | P0 | — |
| P2 Accounts / categories | 3 | 8 | P1 | — |
| P3 Transactions | 4 | 12 | P2 | — |
| P4 Dashboard / analytics | 4 | 16 | P3 | P5 (goals only) |
| P5 Budgets / goals | 3 | 19 | P3 (budgets), P1 (goals) | P4 |
| P6 CSV import | 4 | 23 | P3 | P7 partially |
| P7 Polish / a11y | 3 | 26 | P4–P6 UI complete | — |
| P8 Hardening / delivery | 3 | 29 | all | — |

Contingency: the 3 days already budgeted inside P7–P8 absorb defects found by E2E and accessibility work. A solo build that slips should cut **P7 scope** (not tests) or defer *Should* items, never the import wizard or tenant-isolation tests.

---

## 6. Quality gates

### 6.1 CI pipeline (GitHub Actions)

```yaml
on: [push, pull_request]
concurrency: {group: ci-${{ github.ref }}, cancel-in-progress: true}

jobs:
  api:
    services: {postgres: {image: postgres:16, env: …, ports: [5432:5432], options: health-cmd}}
    steps: [checkout, setup-uv + cache, uv sync --frozen, alembic upgrade head,
            ruff check ., ruff format --check ., mypy app,
            pytest --cov=app --cov-fail-under=85]
  web:
    steps: [checkout, setup-node + npm cache, npm ci,
            npm run lint, npx tsc --noEmit, npm run test -- --watch=false,
            npm run build]
  e2e:
    steps: [checkout, docker compose up -d --build, wait for /health/ready,
            npx playwright test, upload traces/screenshots on failure,
            docker compose logs on failure, docker compose down -v]
  contract:
    steps: [export openapi, git diff --exit-code docs/api/openapi.json]
  images:
    steps: [docker buildx build backend, frontend]
```

- Required checks: `api`, `web`, `e2e`, `contract`.
- `images` runs on `main` and release tags.
- Coverage gate applies to `services/` and `repositories/`; parsers and period math require near-complete coverage.
- Test database is a disposable Postgres service in CI and a separate database (`ledgerly_test`) locally; tests never touch the dev database.

### 6.2 Test matrix

| Layer | Tool | What it must prove | Rough count |
|---|---|---|---|
| Backend unit | pytest | Money helpers, period math (DST, month ends), CSV parsing/mapping, fingerprinting, pacing, delta null-safety | 60+ |
| Backend integration | pytest + httpx + Postgres | Auth rotation/reuse/grace, tenant isolation (every resource), CRUD rules, budget/goal/import transactions, export escaping, rate limits | 80+ |
| Frontend unit | Vitest | Auth store refresh queue, interceptors, filter/URL serialization, pipes/formatting, chart data adapters | 30+ |
| E2E | Playwright | Register→transaction→budget→dashboard, demo login, import happy path, analytics filter+export, delete+undo, theme toggle | 10–12 |
| Accessibility | axe (Playwright) | Zero critical/serious on login, dashboard, transactions, analytics, budgets | 5 |
| Performance | pytest benchmark + Lighthouse | 10k-row list/report budgets, dashboard Lighthouse ≥ 90 | 2 |

### 6.3 Definition of Done (per story)

- [ ] Acceptance criterion implemented and demonstrable in the browser.
- [ ] API contract updated in `03` and OpenAPI regenerated.
- [ ] Validation and error codes match the contract.
- [ ] At least one automated test at the cheapest sufficient layer; tenant isolation test for new resources.
- [ ] Loading, empty, and error states designed.
- [ ] Keyboard and screen-reader sanity check.
- [ ] No new console warnings, lint errors, or type errors.
- [ ] Docs/README touched if behavior changed.

---

## 7. Risks and mitigations

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Custom Tailwind component work overruns | Medium | High | Fixed inventory from SRS §8.4, CDK for behavior, no bespoke calendar popover (native date input + preset shortcuts) |
| CSV format diversity | High | Medium | Explicit supported-convention matrix, fixture-driven development, reject-with-guidance beyond it |
| Angular/Tailwind version churn mid-build | Medium | Medium | Pin at P0, upgrade only with green CI, no experimental APIs |
| Playwright flakiness on Compose | Medium | Medium | Seed via API, `webServer`/`globalSetup` health wait, data-testid discipline, trace artifacts, retries=0 locally |
| Refresh-token races | Medium | Medium | Server grace + client single-flight + integration tests |
| Timezone/DST defects | Medium | High | All boundary logic in one `TimeService`, table-driven tests across zones and DST dates |
| Windows path/volume friction | Medium | Low | Compose-only default, LF enforced via `.gitattributes`, no bind mounts in the default profile |
| Scope creep (transfers, recurrence, multi-currency) | High | High | Out-of-scope list in SRS §5.2; new ideas go to the post-v1 backlog |
| Demo seed drifts from schema | Low | High | Seed uses services/ORM, generated at container start, smoke-tested in E2E |
| Solo-dev fatigue / context switching | Medium | Medium | Vertical slices, weekly demo checkpoint, buffer in P7–P8 |

---

## 8. Architecture decision records (index)

| ADR | Decision | Why it matters |
|---|---|---|
| 0001 | Money as `bigint` minor units | Eliminates float/rounding defects across Python and TypeScript |
| 0002 | Accounts with derived balances; no stored balance | One source of truth; impossible to drift |
| 0003 | Refresh rotation with families, reuse detection, 10 s grace | Demonstrates real session security without device-management UI |
| 0004 | Same-origin nginx deployment and cookie refresh | Removes CORS/CSRF classes of bugs; simplest secure default |
| 0005 | Soft delete only for transactions and contributions | Undo where users need it; archives elsewhere preserve referential history |
| 0006 | Tailwind + CDK custom design system | Required visual differentiation; CDK supplies accessible behavior |
| 0007 | Chart.js wrapped in a theme service | Small, typed, token-driven charts; swappable |
| 0008 | Two aggregate endpoints (dashboard, report) | One round trip per screen; no N+1; simpler caching story |
| 0009 | Router → service → repository layering | Testable rules, tenant scoping in one place, thin HTTP layer |
| 0010 | Import dedupe via SHA-256 fingerprint + partial unique index | Idempotent imports under concurrency; undo releases fingerprints for corrected re-imports |
| 0011 | No RLS; composite FKs + repository scoping | Simpler operations, identical guarantees, testable |
| 0012 | Deterministic demo seed in the image | Reviewers see a populated product immediately |

ADRs live in `docs/adr/NNNN-title.md` with context, decision, consequences, and alternatives considered.

---

## 9. Reviewer experience

### 9.1 Five-minute demo script (also the README walkthrough)

1. `docker compose up --build`; open `http://localhost:8080`; log in as `demo@ledgerly.app` / `DemoPass123!`.
2. Dashboard: 14 months of data, KPI deltas, cash-flow chart, category breakdown; click *Groceries* → filtered transactions.
3. Add a transaction from the drawer (`N`), watch KPIs update, delete it, press *Undo* in the toast.
4. Budgets: show a category over its limit; edit a limit inline.
5. Goals: add a contribution to *Japan trip*; show pace status.
6. Analytics: switch to *Last 6 months*, compare with the previous period, export CSV.
7. Settings → Data: open the import wizard with `docs/demo/sample-bank.csv`, show duplicate detection, commit, then undo the import.
8. Toggle dark mode.

### 9.2 Portfolio packaging

- README first screen: one-paragraph pitch, screenshot (light), badges (CI, coverage), quick start, demo credentials, architecture diagram link.
- `docs/architecture.md`: layer diagram, request lifecycle, data model summary, security model, trade-offs.
- Screenshots: dashboard light/dark, transactions, analytics, import preview, budgets.
- 60–90 s screen recording (GIF or MP4 under 10 MB).
- "What I would do next" section mirroring the post-v1 backlog — signals judgment, not unfinished work.

### 9.3 Things reviewers check (build for them)

- Can I start it without reading source? → one command, healthchecked, seeded.
- Do the numbers add up? → reconciliation tests and visible totals.
- Is multi-user isolation real? → composite FKs, 404 semantics, test suite.
- Is auth more than "JWT in localStorage"? → rotation, reuse detection, cookie flags, CSRF reasoning.
- Is it maintainable? → thin routers, services, tenant-scoped repositories, migrations, ADRs.
- Does it feel designed? → tokens, states, keyboard, responsive, dark mode.

---

## 10. Post-v1 backlog

Ordered by likely value:

1. **Transfers between accounts** with paired transactions and exclusion from income/expense analytics (requires a migration and report-rule changes).
2. **Recurring transactions** (templates + idempotent materialization job).
3. **Budget rollover and threshold alerts** (per-month ledger math, in-app notifications).
4. **Receipt attachments** (object storage abstraction, signed URLs, size limits).
5. **Saved analytics views and scheduled email summaries** (requires the mail infrastructure deliberately deferred).
6. **Multi-currency accounts with manual FX rates** (removes the base-currency lock; conversion layer in reports).
7. **Households/sharing** (membership table, roles, invitation flow — a tenancy redesign, not a feature).
8. **Bank sync** via an aggregator (consent, webhooks, reconciliation).
9. **2FA (TOTP) and email verification/password reset** (completes the account lifecycle).
10. **PWA/offline draft capture** and a mobile shell.
11. **Performance at scale**: monthly partitioning, materialized aggregates, cursor pagination.
12. **Observability**: Prometheus metrics, OpenTelemetry traces, Redis-backed rate limiting.

---

## 11. Immediate next steps (after leaving Plan mode)

1. Confirm the four documents are the accepted baseline; record any change as an SRS revision.
2. `git init`, create the Phase 0 skeleton, commit the ADR index and `.env.example`.
3. Build the walking skeleton: nginx → Angular shell → `/api/v1` → `/health/ready` → Postgres, all in Compose, CI green.
4. Implement Phase 1 (identity) end-to-end and tag an internal `v0.1.0`.
5. Weekly checkpoint: demo the vertical slice against the SRS acceptance criteria, update the risk register, re-baseline only with a written decision.

> **Note:** implementation requires switching out of Plan mode. The plan-mode agent cannot create or modify application files.

---

*End of roadmap. Baseline documents: `01-srs.md`, `02-database-design.md`, `03-api-architecture.md`.*
