# Software Requirements Specification — Ledgerly Personal Finance Platform

| | |
|---|---|
| **Document** | 01 — Software Requirements Specification (SRS) |
| **Product** | Ledgerly (working name, rename freely) |
| **Version** | 1.0 — agreed requirements baseline |
| **Date** | 2026-12-13 |
| **Status** | Approved for planning; implementation not started |
| **Companion docs** | `02-database-design.md`, `03-api-architecture.md`, `04-roadmap.md` |

---

## 1. Purpose and scope

Ledgerly is a portfolio-quality, single-tenant-per-user personal finance web application. A signed-in user records income and expenses against their own accounts and categories, plans monthly category budgets, tracks savings goals, and reviews spending through an interactive dashboard and a filterable analytics report. Data is imported from arbitrary bank CSV exports through a mapping wizard and exported back to CSV.

The system is a three-tier application delivered as Docker images orchestrated by Docker Compose:

- **Presentation:** Angular single-page application (standalone components, signals, Tailwind-based design system).
- **Application:** Python 3.12+ / FastAPI REST API with Pydantic v2 validation, SQLAlchemy 2.0 async ORM, Alembic migrations.
- **Persistence:** PostgreSQL 16+.

This document defines *what* the system must do and the quality bar it must meet. It does not prescribe code. Database structure is in `02`, HTTP contract in `03`, sequencing in `04`.

### 1.1 Primary success criteria

1. A reviewer can run `docker compose up` on a clean machine, open the app, log in with the seeded demo account, and understand the product within two minutes.
2. The codebase demonstrates senior-level judgment: strict tenant isolation, money-safe arithmetic, refresh-token rotation, reversible deletes, testable architecture, documented trade-offs.
3. Every mandatory requirement in the brief is implemented end-to-end (UI → API → database) and covered by at least one automated test layer.
4. The interface looks like a real fintech product: calm, dense-but-breathable, light-first with a working dark mode, keyboard-accessible, responsive to 360 px.

### 1.2 Mandatory technology constraints

Angular, TypeScript, Python, FastAPI, Pydantic, PostgreSQL, Docker, Docker Compose, JWT authentication. Additional libraries are permitted where they reduce risk (for example Angular CDK for accessible primitives, Chart.js for charts, SQLAlchemy/Alembic for data access and migrations) and are recorded as decisions in `04-roadmap.md` §8.

---

## 2. Product summary

### 2.1 Vision

> "The personal finance app I would actually use: fast entry, honest numbers, and a dashboard that answers 'where did my money go?' in one screen."

### 2.2 Personas

| Persona | Context | Needs | Success signal |
|---|---|---|---|
| **Maya, 29, salaried professional** | Pays rent and bills from one checking account, saves for a trip | Quick entry, monthly budget guardrails, visible savings progress | Adds a transaction in < 15 s; knows remaining grocery budget at a glance |
| **Daniel, 35, freelancer** | Irregular income, several accounts, spreadsheets today | Import bank CSVs, categorize in bulk, compare months | Imports 3 months of history in < 2 min and trusts the totals |
| **Priya, engineering hiring manager** *(reviewer persona)* | Evaluates portfolio projects in 10 minutes | Clear README, one-command start, visible engineering depth | Understands scope, sees tests and architecture docs, finds no red flags |

### 2.3 Portfolio narrative

The project must tell a coherent story: **domain modeling → secure multi-user API → trustworthy financial math → polished UX → verified quality.** Marketing screenshots without tests, or tests without usable UI, both fail this narrative.

---

## 3. Glossary and financial definitions

| Term | Definition |
|---|---|
| **Base currency** | The single ISO 4217 currency chosen at registration. Every account and amount in the user's workspace uses it. Locked once financial data exists. |
| **Minor units** | Money stored and transmitted as integer minor units (cents for USD/EUR). No binary floating point anywhere in the stack. |
| **Account** | A funding source: checking, savings, cash, or credit card. Balances are derived, never stored. |
| **Category** | Flat classification of a transaction as income or expense. Seeded per user, renameable, archivable. |
| **Transaction** | One dated movement of money in or out of an account, with a category, positive amount, description, optional notes and tags. |
| **Income** | Sum of non-deleted transactions whose category kind is `income` in the selected period. |
| **Expense** | Sum of non-deleted transactions whose category kind is `expense` in the selected period. |
| **Net** | Income − Expense. |
| **Savings rate** | Net ÷ Income, expressed as a percentage; `null` when income is zero. |
| **Budget** | A per-category spending limit for one calendar month. |
| **Budget spent** | Sum of non-deleted expenses in that category within the month, in the user's timezone. |
| **Goal progress** | Sum of non-deleted contributions ÷ target amount. |
| **Refund convention** | A refund is recorded as an **income** transaction, typically in *Other Income*. v1 does not net refunds against the original expense category, so category spend reflects gross expenses; this trade-off is called out in the UI help and the README. |
| **Period** | A half-open date range `[start, end)`. All report totals use half-open ranges to avoid boundary double counting. |
| **Soft delete** | A transaction is marked `deleted_at`, excluded from all reads and aggregates, and can be restored within the undo window. |

**Month boundaries** are computed in the user's stored IANA timezone, never in the database server's timezone. Transaction dates are calendar dates (`DATE`), not instants, so a transaction never shifts days when the user travels.

---

## 4. Constraints and assumptions

### 4.1 Confirmed product decisions

| # | Decision |
|---|---|
| D1 | One user owns all their data. No sharing, households, or roles in v1. |
| D2 | One base currency per user; no FX conversion in v1. |
| D3 | Accounts with computed balances; **no transfers between accounts** in v1 (see §5.2 and the refund/credit-card conventions in §3). |
| D4 | Categories are flat, seeded on registration, and archivable. |
| D5 | Transactions support notes, flat tags, soft delete with undo. No splits, recurrence, or attachments. |
| D6 | Budgets are per-category monthly limits only: no rollover, no notifications, no copying between months. |
| D7 | Savings goals are funded by manually logged contributions, not linked transactions. |
| D8 | CSV import is a generic column-mapping wizard with preview, validation, and duplicate detection. |
| D9 | Access JWT (15 min) + rotating refresh token in an HttpOnly cookie with reuse detection. |
| D10 | Modern Angular: standalone components, signals, typed reactive forms, lazy routes, functional guards/interceptors. |
| D11 | Tailwind + in-house design system, with Angular CDK for accessible behavior primitives. Light-first, dark mode included. |
| D12 | Full test pyramid (pytest, frontend unit tests, Playwright E2E) and GitHub Actions CI. |
| D13 | Demo runs via `docker compose up` with a seeded demo account and 14 months of realistic data. |

### 4.2 Assumptions

- English-only UI; amounts and dates formatted with `Intl` for the user's locale, defaulting to `en-US`.
- Single-region demo deployment; no HA, no horizontal scaling requirement, no background worker infrastructure.
- Email is an identifier only. No verification, password-reset email, or notification email in v1.
- The reviewer has Docker Desktop (or Docker Engine + Compose v2) and a modern browser.
- Secrets come from environment variables; a committed `.env.example` documents them; no secrets in git.
- The repository starts empty and will be initialized as a git repository during Phase 0.

### 4.3 Non-goals

Bank/Open Banking integrations, mobile native apps, multi-tenant organizations, accounting-grade double-entry ledger, tax reporting, investment tracking, receipt OCR, real-time collaboration.

---

## 5. Scope

### 5.1 In scope (v1)

| Area | Included |
|---|---|
| Identity | Registration, login, logout, logout-all, token refresh with rotation and reuse detection, profile editing, password change, account deletion |
| Accounts | CRUD for checking/savings/cash/credit-card, opening balance, computed balance, archive/unarchive, guarded hard delete |
| Categories | Seeded defaults, create/rename/recolor/archive, kind-specific grouping |
| Transactions | Create/read/update/soft-delete/restore, notes, tags, rich filtering, sorting, pagination, filtered totals |
| Dashboard | Month selector, KPI cards with month-over-month deltas, 12-month cash-flow chart, category breakdown with drill-down |
| Analytics | Arbitrary date range, account/category/type/tag/amount filters, summary, monthly series, category table, period comparison, URL-persisted filter state |
| Budgets | Monthly per-expense-category limits, upsert/delete, spent/remaining progress, suggestion from 3-month average |
| Goals | CRUD goals, contribution log, progress, deadline pacing, archive |
| CSV | Analyze/upload, encoding + delimiter detection, mapping wizard, preview with row errors, duplicate detection, commit, import history, undo import, filtered export |
| Platform | Health endpoints, OpenAPI in dev, rate limiting, request IDs, structured logs, deterministic seed script, one-command startup |
| Quality | Lint, type checks, unit/integration/E2E suites, CI pipeline, architecture and API docs |

### 5.2 Explicitly out of scope (v1)

Transfers, recurring transactions, split transactions, attachments, multi-currency/FX, households/sharing, email flows, 2FA, budget rollover and alerts, push/in-app notifications, top-merchant analytics, heatmaps, waterfall charts, PWA/offline, i18n, admin console, backups/DR automation.

**Transfers caveat:** because transfers are out of scope, moving money between accounts is represented with two transactions (expense from the source, income to the destination) or is simply not recorded. The SRS acknowledges this limitation; the schema reserves no transfer columns so the eventual addition stays a deliberate migration, not dead weight.

### 5.3 MoSCoW summary

- **Must:** everything in §5.1 except items marked *Should* below.
- **Should:** budget suggestion from 3-month average; undo-import; keyboard shortcuts (`N` new transaction, `/` focus search); logout-all; category reordering; saved analytics presets.
- **Could (post-v1):** transfers, recurring templates, receipt attachments, rollover budgets, budget alerts, multi-currency, household sharing, 2FA, email verification.
- **Won't (v1):** listed in §5.2.

---

## 6. Use cases

### UC-01 First-run registration
**Actor:** new visitor. **Trigger:** clicks *Create account*.
1. User submits display name, email, password, base currency, timezone (pre-filled from the browser).
2. System validates password policy and normalizes email; rejects duplicates with a clear, non-leaky message.
3. System creates the user, seeds default categories, and issues an access token plus a refresh cookie.
4. User lands on the dashboard with a guided empty state: *Create your first account*.
**Alternate:** weak password or invalid currency → inline field errors, form state preserved.

### UC-02 Log a transaction quickly
**Actor:** authenticated user. **Trigger:** clicks *Add transaction* or presses `N`.
1. A right-side drawer opens with account, type toggle (expense/income), amount, category, date (today in user's timezone), description, notes, tags.
2. Category list is filtered by the selected type; last-used account is preselected.
3. On submit, the API derives transaction kind from the category and persists the row.
4. Toast confirms with *Undo* for 10 seconds; KPI cards and charts update.
**Alternate:** server rejects (archived category) → drawer stays open with the field flagged.

### UC-03 Remove a mistake
**Actor:** user. **Trigger:** deletes a transaction from the list or detail.
1. Row is soft-deleted, disappears from list and aggregates.
2. Toast offers *Undo*; choosing it restores the row (idempotent).
3. After the toast expires, restore remains possible from the API and the transaction detail deep link.

### UC-04 Import a bank CSV
**Actor:** user with an export file. **Trigger:** *Import CSV* in Settings.
1. Uploads a file (≤ 5 MB) and picks the target account.
2. System detects encoding, delimiter, and headers, and presents a column-mapping step: date, description, amount **or** debit/credit columns, optional category text, date format, decimal separator, sign convention.
3. Preview shows the first 20 mapped rows, per-row validation errors, and a duplicate count based on row fingerprint.
4. Commit imports valid, non-duplicate rows atomically; the result reports imported / skipped-duplicate / invalid counts.
5. Import appears in history; *Undo import* soft-deletes the batch's transactions.

### UC-05 Review the month
**Actor:** user. **Trigger:** opens the dashboard.
1. Dashboard defaults to the current month in the user's timezone.
2. Sees income, expenses, net, savings rate with deltas vs the previous month; a 12-month cash-flow chart; category breakdown.
3. Clicking a category slice navigates to Transactions filtered to that category and month.

### UC-06 Compare spending periods
**Actor:** user. **Trigger:** opens Analytics, selects *Last 3 months*.
1. Filters (range, accounts, categories, type, tags, amount bounds) are reflected in the URL.
2. Summary, monthly series, category table, and comparison vs the prior equal-length period render consistently.
3. Clearing filters returns to the default 3-month view; export uses the same filters.

### UC-07 Manage monthly budgets
**Actor:** user. **Trigger:** opens Budgets for the current month.
1. Sees all expense categories with limit, spent, remaining, and percentage; overspend is visually distinct.
2. Sets or edits a limit inline; totals update immediately.
3. If no limits exist, offers suggested limits derived from the trailing 3-month average spend.

### UC-08 Track a savings goal
**Actor:** user. **Trigger:** creates *Japan trip* with target and deadline.
1. Goal shows progress ring, remaining amount, and pace status (on track / behind).
2. Logging a contribution updates progress and history; deleting a contribution restores the prior state.
3. Reaching the target marks the goal achieved; the user may archive it.

### UC-09 Analyze and export
**Actor:** user. **Trigger:** filters transactions to Q4 and clicks *Export*.
1. Server streams a UTF-8 CSV of the full filtered set (not just the current page).
2. Export is protected against spreadsheet formula injection; filename includes the range.

### UC-10 Sign out everywhere
**Actor:** user on a lost device. **Trigger:** *Log out all devices*.
1. All refresh-token families for the user are revoked immediately.
2. Existing access tokens remain valid for at most their 15-minute lifetime — a documented, deliberate trade-off shown in the UI copy.

---

## 7. Functional requirements

Priorities: **M** must, **S** should. Each requirement is independently testable. "AC" = acceptance criteria summary.

### 7.1 Authentication and identity (AUTH)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-AUTH-01 | Register with display name, email, password, base currency, timezone. | M | 201 returns user + tokens; categories seeded in the same transaction |
| FR-AUTH-02 | Passwords ≥ 10 chars, not entirely numeric, not in a common-password blocklist; hashed with Argon2id. | M | Hash verifies; plaintext never logged or stored |
| FR-AUTH-03 | Login with email/password; identical error for unknown email and wrong password. | M | 401 `invalid_credentials`; timing does not reveal account existence |
| FR-AUTH-04 | Issue a 15-minute access JWT and a 7-day rotating refresh token in an HttpOnly, SameSite=Lax, Secure (prod) cookie scoped to `/api/v1/auth`. | M | Cookie flags asserted in integration test |
| FR-AUTH-05 | Rotate the refresh token on every use; detect reuse of a rotated token and revoke the entire token family. | M | Replay test: old token → 401 `token_reuse`, family dead |
| FR-AUTH-06 | Refresh is idempotent for concurrent requests from multiple tabs within a 10-second grace window. | S | Two parallel refreshes both succeed and share one successor |
| FR-AUTH-07 | Logout revokes the current family and clears the cookie; logout-all revokes every family. | M | 204; refresh afterwards fails |
| FR-AUTH-08 | Change password requires the current password and revokes all other sessions. | M | Other family refresh fails; current session may continue |
| FR-AUTH-09 | Users can read/update display name and timezone; base currency is editable only while no financial data exists. | M | 409 `currency_locked` after first account/transaction |
| FR-AUTH-10 | Account deletion requires the password, hard-deletes the user and cascades all data. | S | 204; login and refresh fail afterwards |
| FR-AUTH-11 | Auth endpoints are rate limited (login 5/min per email+IP; register 3/hour per IP). | M | 429 `rate_limited` with `Retry-After` |
| FR-AUTH-12 | Auth pages implement inline validation, password visibility toggle, pending/disabled states, and a redirect back to the originally requested route. | M | Deep link `/app/analytics?…` survives login |

### 7.2 Accounts (ACC)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-ACC-01 | Create an account with name, type, opening balance, color. | M | Listed with computed balance |
| FR-ACC-02 | List accounts with `balance_minor` = opening balance + income − expenses (non-deleted). | M | Matches SQL aggregate in integration test |
| FR-ACC-03 | Credit-card balances are liabilities: negative balance means money owed; UI labels it *Owed*. | M | Sign convention covered by test |
| FR-ACC-04 | Rename, recolor, change type; archive/unarchive. | M | Archived accounts excluded from pickers by default |
| FR-ACC-05 | Hard delete allowed only when the account has no transactions (including soft-deleted) and no import history. | M | 409 `account_not_empty` otherwise; archiving always available |
| FR-ACC-06 | Archived accounts remain visible in historical transactions and reports. | M | Report totals unchanged after archiving |

### 7.3 Categories (CAT)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-CAT-01 | Seed income and expense categories on registration. | M | 12 expense + 4 income defaults |
| FR-CAT-02 | Create, rename, recolor, archive; names unique per kind case-insensitively among active categories. | M | 409 `duplicate_category` |
| FR-CAT-03 | Category kind is immutable after creation. | M | 422 on attempted kind change |
| FR-CAT-04 | Categories are archived rather than hard-deleted; historical transactions keep their category. | M | No delete endpoint; archive hides the category from new-entry pickers |
| FR-CAT-05 | Archived categories keep historical transactions intact but are hidden from new-entry pickers. | M | Transaction detail still renders the category |
| FR-CAT-06 | Tags are user-scoped, case-insensitively unique, and limited to 10 per transaction. | M | 422 beyond limit |

### 7.4 Transactions (TXN)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-TXN-01 | Create a transaction with account, category, positive amount, date, description, optional notes and tags; kind derives from category. | M | Composite FK prevents kind/category mismatch |
| FR-TXN-02 | Update any editable field; changing category recomputes kind atomically. | M | No window with inconsistent kind |
| FR-TXN-03 | Soft delete and restore, both idempotent. | M | Aggregates exclude deleted rows |
| FR-TXN-04 | List with filters: date range (default current month), accounts, categories, kind, tags, text (description/notes), amount bounds. | M | Combined filters AND across types, OR within a type |
| FR-TXN-05 | Sort by date, amount, or created time (asc/desc); paginate 25 default, 100 max. | M | Stable ordering via (date, id) tiebreak |
| FR-TXN-06 | List response includes totals for the **entire filtered set**, not the page. | M | Totals independent of pagination |
| FR-TXN-07 | Amounts must be positive integers in minor units; date cannot be in the future beyond today in the user's timezone. | M | 422 with field errors |
| FR-TXN-08 | Description 1–200 chars; notes ≤ 2000; ≤ 10 tags. | M | Validation errors are field-scoped |
| FR-TXN-09 | Transactions are strictly scoped to the authenticated user; cross-user access returns 404, not 403. | M | Tenant isolation integration suite |
| FR-TXN-10 | Quick-add drawer is reachable globally, remembers the last-used account, and supports keyboard-only entry. | S | Focus trap, Esc closes, Enter submits |
| FR-TXN-11 | List view provides month grouping, running totals per group, and an inline delete with undo. | S | Keyboard accessible |
| FR-TXN-12 | Empty, loading (skeleton), and error (retryable) states exist for every list. | M | Verified in E2E |

### 7.5 Dashboard (DASH)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-DASH-01 | Month selector with previous/next and *This month*; never navigates beyond available history. | M | Month string `YYYY-MM` in URL state |
| FR-DASH-02 | KPI cards: income, expenses, net, savings rate, each with delta vs previous calendar month. | M | Deltas null-safe when prior month is empty |
| FR-DASH-03 | 12-month cash-flow chart: income and expense bars plus a net line, tooltips with exact amounts. | M | Values match `/analytics/report` for same filters |
| FR-DASH-04 | Category breakdown for the selected month as a donut plus ranked list with share percentages; selecting a slice opens filtered transactions. | M | Shares sum to 100 % ± 0.1 |
| FR-DASH-05 | Dashboard renders in one API call (plus account-independent auth), with skeletons and empty states. | M | Network panel shows a single report request |

### 7.6 Analytics (AN)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-AN-01 | Arbitrary date range with presets: this month, last month, last 3/6/12 months, year to date, custom. | M | Range boundaries inclusive-exclusive |
| FR-AN-02 | Filters: accounts (multi), categories (multi), kind, tags (multi), amount min/max, text search. | M | Same filter semantics as transactions list |
| FR-AN-03 | Summary block: income, expenses, net, savings rate, transaction count, average expense. | M | Recomputed for filtered set |
| FR-AN-04 | Monthly series for the selected range, zero-filled for months without data. | M | Zero-filled, ordered |
| FR-AN-05 | Category table: amount, share of expenses, transaction count, average; sortable columns. | M | Totals reconcile with summary |
| FR-AN-06 | Period comparison against the previous equal-length period (or previous month for monthly presets): absolute and percentage deltas per category. | M | Percentage null when baseline is zero |
| FR-AN-07 | Filter state is encoded in the URL and restored on reload/back navigation. | S | Shareable link reproduces the view |
| FR-AN-08 | Empty and single-data-point states are explicit, never blank charts. | M | E2E covers no-data account |
| FR-AN-09 | Export CSV for the current filtered set from both Transactions and Analytics. | M | Row count equals filtered total |

### 7.7 Budgets (BUD)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-BUD-01 | Navigate months; limits are scoped to `(user, category, month)`. | M | Unique constraint enforced |
| FR-BUD-02 | Upsert and delete a limit per expense category per month. | M | 200/201 semantics; income categories rejected |
| FR-BUD-03 | Progress: spent, remaining (can be negative), used %, overspend state. | M | Spent respects soft deletes and month boundaries in user tz |
| FR-BUD-04 | Summary row: total budgeted, total spent against budgeted categories, total remaining. | M | Sums match per-row values |
| FR-BUD-05 | When no limits exist, suggest limits from the trailing 3-month average per category. | S | Suggestion is opt-in, editable |
| FR-BUD-06 | Category archive leaves its historical budgets readable. | M | Archived category shown as archived label |

### 7.8 Savings goals (GOAL)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-GOAL-01 | Create goal with name, target, optional deadline, optional note. | M | Target > 0 |
| FR-GOAL-02 | Log, edit, delete contributions (amount, date, note). | M | Deleting restores recalculated progress |
| FR-GOAL-03 | Progress = contributed ÷ target, capped display at 100 % with overflow amount shown. | M | Rounding documented |
| FR-GOAL-04 | Pace status: on track / behind / achieved based on elapsed time vs progress. | S | Deterministic given today's date in user tz |
| FR-GOAL-05 | Reaching the target presents the goal as achieved; the user may archive it without losing the achieved state. | M | Status derived from contributions, not user-editable |
| FR-GOAL-06 | Goal deletion is blocked while contributions exist; archiving is always allowed. | M | 409 with remedy |

### 7.9 CSV import and export (CSV)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-CSV-01 | Upload `.csv`/`.txt` ≤ 5 MB, ≤ 20 000 rows, target account required. | M | 413/422 beyond limits |
| FR-CSV-02 | Detect UTF-8 (with/without BOM), UTF-16, and Windows-1252; detect comma, semicolon, tab delimiters; detect header row. | M | Fixtures per encoding |
| FR-CSV-03 | Column mapping for date, description, amount or debit+credit, optional category text; user selects date format and decimal separator. | M | Mapping persisted on the batch |
| FR-CSV-04 | Sign convention options: signed amount, or debit/credit columns, or *expenses are negative*. | M | Preview reflects choice |
| FR-CSV-05 | Preview shows 20 mapped rows with row numbers, validity, normalized amount/date, and errors. | M | Invalid rows never silently dropped |
| FR-CSV-06 | Duplicate detection via SHA-256 fingerprint of account + date + amount + normalized description; duplicates are reported and skipped. | M | Re-importing the same file imports zero rows |
| FR-CSV-07 | Commit is atomic and idempotent; partial failure rolls back entirely. | M | Commit twice → second is 409 `import_already_committed` |
| FR-CSV-08 | Import history lists batches with counts and status; *Undo import* soft-deletes the batch's transactions and releases their fingerprints so a corrected file can be re-imported. | S | Undo restores analytics; committed batches still block duplicates |
| FR-CSV-09 | Rows may optionally map a CSV category name to an existing category; otherwise the chosen fallback category is used. | S | Unmapped → the seeded *Other* category |
| FR-CSV-10 | Export honors active filters, includes all matching rows, uses RFC 4180 quoting and UTF-8 BOM, and neutralizes formula-injection prefixes (`= + - @`). | M | Fixture asserts escaping |
| FR-CSV-11 | Import/export actions are audit-logged (counts, filename hash, timestamps) without storing file contents after commit. | S | Raw file bytes not retained |

### 7.10 Settings and platform (SET/PLAT)

| ID | Requirement | P | AC |
|---|---|---|---|
| FR-SET-01 | Settings surfaces: profile, security, accounts, categories, import/export, appearance, danger zone. | M | Reachable from avatar menu |
| FR-SET-02 | Theme preference: system / light / dark, persisted locally and applied without flash of wrong theme. | M | Preference survives reload |
| FR-SET-03 | Health endpoints: `/health/live` (process) and `/health/ready` (DB round-trip). | M | Ready returns 503 when DB is down |
| FR-PLAT-01 | Every API response carries `X-Request-ID`; structured JSON logs include request ID, route, status, latency, and user ID (never email or bodies). | M | Log assertion in test |
| FR-PLAT-02 | Errors use one envelope with a stable machine-readable `code`. | M | Contract test |
| FR-PLAT-03 | OpenAPI is generated from code, served in dev, and drift-checked in CI. | M | CI fails on uncommitted schema diff |
| FR-PLAT-04 | `docker compose up --build` yields a working stack; migrations run automatically; demo seed is idempotent. | M | Fresh-volume smoke script |
| FR-PLAT-05 | Demo account exists with 14 months of data, multiple accounts, budgets, goals, and a prior import. | M | README credentials work |
| FR-PLAT-06 | README covers architecture, quick start, demo login, screenshots, test commands, and trade-offs. | M | Reviewer can start in < 5 min |

---

## 8. User experience and design requirements

### 8.1 Information architecture

```
/                     → redirect (dashboard if authed, marketing/login if not)
/login, /register     → guest-only auth shell
/app                  → authenticated shell (sidebar + topbar)
  /dashboard          → KPIs, cash-flow, category breakdown
  /transactions       → filterable list + detail panel
  /analytics          → range filters, summary, series, comparison
  /budgets            → monthly limits and progress
  /goals              → goal cards + detail with contributions
  /settings           → profile | security | accounts | categories | data | appearance
```

Auth guards are functional; `guestGuard` prevents signed-in users from seeing auth pages; unknown routes render a designed 404. Each lazy route preloads on idle.

### 8.2 Screen inventory

| Screen | Primary content | Key interactions |
|---|---|---|
| Login / Register | Split layout: brand panel + form card | Inline validation, show password, currency/timezone pickers at signup |
| Dashboard | 4 KPI cards, cash-flow chart, category donut + list | Month stepper, hover tooltips, click-through to filtered transactions |
| Transactions | Filter bar, grouped list, totals bar, pagination | Quick filters, sort, delete + undo, open detail drawer |
| Transaction drawer | Form in a right-side sheet | Type toggle, autocomplete category, tag chips, keyboard submit |
| Analytics | Filter bar, 4 summary tiles, series chart, category table, comparison table | Presets, multi-select popovers, URL sync, export |
| Budgets | Month stepper, summary, category rows with progress | Inline limit editing, suggestion flow, overspend badges |
| Goals | Goal cards grid + detail drawer | Add contribution, edit target, pace indicator |
| Import wizard | 3 steps (upload → map → preview/commit) | Stepper, sample preview, error table, commit summary |
| Settings | Sectioned forms and tables | Destructive confirmations, toast feedback |
| Empty / error / 404 | Illustrated, action-oriented | Single clear next action |

### 8.3 Core flows

1. **First run:** register → create account → add first transaction → dashboard populated → budget nudge.
2. **Daily use:** dashboard glance → quick add → toast with undo.
3. **Monthly review:** budgets page → overspend category → drill into transactions → export or adjust next month.
4. **Bulk onboarding:** import wizard → preview corrections → commit → analytics populated.

### 8.4 Design system requirements

- **Tokens, not hardcoded values.** Semantic CSS custom properties for canvas, surface, ink, muted, border, accent, positive, negative, warning; spacing scale (4 px base); radii 8/12/16; two elevation levels. Dark mode overrides tokens under a `dark` class.
- **Starter palette (light):** canvas `#F7F8FA`, surface `#FFFFFF`, surface-alt `#F1F5F9`, ink `#0B1220`, muted `#55637A`, border `#E3E8EF`, accent `#4F46E5`, positive `#047857`, negative `#B42318`. **Dark:** canvas `#0B1220`, surface `#111A2B`, surface-alt `#172033`, ink `#E6EAF2`, muted `#93A0B5`, border `#223049`, accent `#818CF8`.
- **Typography:** Inter variable, 14 px base, 12/14/16/20/28/36 scale, tabular figures everywhere money appears. Numbers right-aligned in tables.
- **Charts:** one shared chart theme service reading design tokens; colorblind-safe categorical palette; no chart relies on color alone; every chart has an accessible data-table alternative in a disclosure.
- **Components:** button, input, select, combobox, date field (native input with presets), segmented control, badge, card, table, drawer, dialog, toast, tooltip, popover, progress bar/ring, skeleton, empty state. Behavior from Angular CDK (overlay, focus trap, a11y); visuals from Tailwind.
- **Motion:** 120–180 ms, eased; disabled under `prefers-reduced-motion`.

### 8.5 Interaction and state requirements

- Every mutation gives feedback: optimistic where safe, toast with undo for deletes, inline field errors on validation, non-blocking error banner on transport failure.
- Lists never jump: skeletons match final layout; pagination keeps scroll position.
- Forms preserve input on failure; no double submits (pending state + disabled control).
- Destructive actions (account deletion, goal deletion, import undo) require typed or explicit confirmation.
- Loading, empty, error, and partial-data states are designed for every screen — not afterthoughts.

### 8.6 Accessibility and responsiveness

- WCAG 2.1 AA: contrast ≥ 4.5:1 for text, visible focus rings, semantic landmarks, labelled inputs, `aria-live` for toasts, keyboard-complete flows.
- Full keyboard operation: drawer focus trap, Esc to close, arrow-key navigation in menus, `N` for new transaction, `/` to focus search.
- Responsive from 360 px: sidebar becomes a bottom navigation for primary destinations; tables become stacked cards below `md`; charts resize without clipping; no horizontal page scroll.

---

## 9. Non-functional requirements

### 9.1 Security

| ID | Requirement |
|---|---|
| NFR-SEC-01 | Tenant isolation enforced in the repository layer from the token subject only; user IDs are never accepted from request bodies or query strings. Cross-user reads/writes return 404. |
| NFR-SEC-02 | Passwords: Argon2id (memory 64 MiB, iterations 3, parallelism 4, tuned at implementation). No password material in logs or error bodies. |
| NFR-SEC-03 | JWT: HS256 with a ≥ 32-byte secret from the environment, `iss`, `aud`, `sub`, `iat`, `exp`, `jti`, `typ` claims; 15-minute TTL. Refresh tokens are opaque 256-bit values, stored only as SHA-256 hashes. |
| NFR-SEC-04 | Refresh rotation with family tracking and reuse detection; absolute family lifetime 30 days; revocation is immediate for refresh, bounded at 15 minutes for access tokens (documented). |
| NFR-SEC-05 | Cookie flags: `HttpOnly`, `SameSite=Lax`, `Secure` outside local development, `Path=/api/v1/auth`, `__Secure-` prefix in production. Origin header validated on cookie-authenticated mutations. |
| NFR-SEC-06 | Auth rate limiting plus per-user request quotas; login errors are generic; registration does not disclose whether an email exists beyond the unavoidable 409 (documented trade-off). |
| NFR-SEC-07 | CORS allowlist from configuration; no wildcard with credentials. Same-origin deployment in Compose (nginx proxies `/api`). |
| NFR-SEC-08 | Input validation on every endpoint via Pydantic; uploads restricted by content type, size, and row count; CSV export neutralizes formula injection. |
| NFR-SEC-09 | Security headers: CSP, `X-Content-Type-Options`, `Referrer-Policy`, `X-Frame-Options`/`frame-ancestors`, HSTS in production. |
| NFR-SEC-10 | No secrets in git; `.env.example` only; dependency and container vulnerability scan in CI (non-blocking report initially). |
| NFR-SEC-11 | PII minimization: logs contain user ID and email hash, never tokens, bodies, amounts, or full email. |

### 9.2 Performance

- API p95 < 300 ms for list/report endpoints at 10 000 transactions per user on a laptop-class machine.
- Transaction list first page < 500 ms end-to-end including rendering; chart updates < 200 ms after filter change.
- Dashboard is one aggregate call; analytics is one report call; no N+1 queries (assert via query-count tests).
- Frontend initial bundle within Angular budget (≤ 500 kB gzipped initial, lazy route chunks ≤ 150 kB); Lighthouse performance ≥ 90 on the dashboard with demo data.
- Database indexes defined in `02` must be validated with `EXPLAIN` for the three heaviest queries (list, dashboard, report).

### 9.3 Reliability and data integrity

- Money is integer minor units end-to-end; no floats in API, ORM, or TypeScript math.
- All multi-row writes (registration seeding, CSV commit, undo import) run in a single database transaction.
- Soft-deleted rows are invisible to every read path including aggregates, balances, budgets, goals, imports, and exports.
- Unique constraints backstop business rules: email, active category names, tag names, budgets per category-month, import fingerprints, refresh hashes.
- Every migration upgrades and downgrades cleanly; CI runs upgrade → downgrade → upgrade against a scratch database. Deployments apply migrations forward only, and destructive changes require a documented backup step.
- Graceful shutdown of the API and connection-pool draining on SIGTERM.

### 9.4 Usability and compatibility

- Supported browsers: last two versions of Chrome, Edge, Firefox, Safari; 360 px minimum viewport.
- Timezone-correct month boundaries; locale-aware currency and date formatting.
- All user-facing error messages are actionable, non-technical, and never expose stack traces or SQL.

### 9.5 Observability

- JSON logs with request ID, route, method, status, duration, user ID hash; startup logs configuration summary with secrets redacted.
- `/health/live` and `/health/ready`; Compose healthchecks gate dependent services.
- Frontend global error handler reports to the console in dev and shows a friendly boundary in prod; API errors surface request ID for support.

### 9.6 Privacy and lifecycle

- Account deletion removes all rows via cascading deletes and clears the refresh cookie.
- Imported raw file bytes are not persisted beyond the analysis/commit cycle; parsed rows are retained with the batch for audit and undo.
- No third-party analytics, fonts, or chart CDNs; everything self-hosted.

---

## 10. Release criteria

v1 is releasable when all of the following hold:

1. Every **Must** requirement above is implemented and demonstrable in the UI.
2. Backend: `ruff`, `mypy`, and `pytest` pass; coverage ≥ 85 % on `services/` and `repositories/`; tenant-isolation and refresh-reuse suites green.
3. Frontend: `eslint`, `tsc --noEmit`, unit tests, and production build pass; no console errors on primary flows.
4. E2E: register → account → transaction → budget → dashboard; demo login; CSV import happy path; analytics filter + export; delete + undo. All green in CI against Compose.
5. Accessibility: axe scan clean on the five primary screens; keyboard-only walkthrough of quick-add and import wizard.
6. Fresh-clone smoke test: `docker compose up --build` → seeded demo login works in under five minutes on a clean Docker state.
7. Documentation complete: README, architecture, OpenAPI, ADRs, screenshots.
8. No known severity-1 or severity-2 defects; medium defects documented.

---

## 11. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Custom Tailwind components consume more time than expected | Delays polish phase | Use CDK for behavior; build only the 15 components in §8.4; freeze the inventory |
| CSV edge cases (encodings, decimal commas, signed vs debit/credit) balloon | Import slips | Fixture-driven parser with an explicit matrix; cap scope at the five supported conventions; reject unknown formats with guidance |
| Timezone/month-boundary bugs corrupt reports | Trust loss | Compute boundaries in Python with `zoneinfo`; store dates as `DATE`; boundary tests for UTC±, DST transitions |
| Refresh-token races across tabs log users out | Frustration | Frontend single-flight refresh queue + server 10 s grace window + reuse detection tests |
| Chart library bloat or theming mismatch | Performance/visual inconsistency | Wrap Chart.js behind one `ChartThemeService`; lazy-load chart module; budget check in CI |
| Scope creep (transfers, recurring, multi-currency) | Missed deadline | Explicit out-of-scope list; changes require a written decision and roadmap re-baseline |
| Demo seed drifts from schema | Broken first impression | Seed script uses the same service layer/ORM as the API; smoke-tested in CI |
| Over-engineering the auth flow | Complexity without payoff | Fixed token lifetimes and one documented trade-off; no device-management UI in v1 |

---

## 12. Open decisions (non-blocking)

| # | Question | Default if unanswered |
|---|---|---|
| O1 | Final product name and visual brand mark | "Ledgerly" with a simple wordmark |
| O2 | Whether to include a marketing landing page at `/` | Skip; redirect to login with a brand panel |
| O3 | Whether demo mode is read-only | No; demo account is fully writable and resettable via script |
| O4 | Hosted public demo | Not in v1; Compose-only per decision D13 |

---

*End of SRS. Database structure: `02-database-design.md`. HTTP contract: `03-api-architecture.md`. Delivery plan: `04-roadmap.md`.*
