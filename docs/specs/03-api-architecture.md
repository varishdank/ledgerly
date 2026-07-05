# API Architecture — Ledgerly Personal Finance Platform

| | |
|---|---|
| **Document** | 03 — API architecture and HTTP contract |
| **Style** | REST/JSON over HTTPS, versioned path, cookie-based refresh |
| **Stack** | FastAPI, Pydantic v2, SQLAlchemy 2.0 async, PostgreSQL 16 |
| **Companion docs** | `01-srs.md`, `02-database-design.md`, `04-roadmap.md` |

---

## 1. Architecture overview

### 1.1 Layers

```
HTTP ──▶ routers/            thin: auth dependency, request validation, status codes
          services/          business rules, transactions, period math, authorization
            repositories/    SQL via SQLAlchemy 2.0 async; always tenant-scoped
              models/        ORM entities (never returned from routers)
          schemas/           Pydantic v2 request/response models (never ORM objects)
          core/              config, security, errors, logging, rate limiting
```

Rules:

- **Routers** never contain business rules and never touch the ORM session directly.
- **Services** own transaction boundaries (`async with session.begin()`), call repositories, and raise domain errors.
- **Repositories** only accept `user_id` from the authenticated principal — never from a request payload.
- **Schemas** are separate request (`*Create`, `*Update`) and response (`*Read`) models; responses may embed denormalized display fields (account name, category color) to keep the SPA to one call per screen.
- **Period math** (month boundaries, "today") lives in a `TimeService` using `zoneinfo` and the user's stored timezone.

### 1.2 Request lifecycle

```mermaid
flowchart LR
    A[nginx] --> B[request-id + access log]
    B --> C[security headers + CORS]
    C --> D[route dependency: Bearer JWT]
    D --> E[load user, check is_active]
    E --> F[Pydantic validation]
    F --> G[service: rules + transaction]
    G --> H[repository: SQL]
    H --> I[response model]
    G -. domain error .-> J[error handler: envelope]
```

Authentication requires one indexed user lookup per request. This is deliberate: it enforces `is_active`, gives the service the user's timezone and base currency, and keeps revoked accounts effective immediately. It costs one primary-key read on a pooled local connection.

### 1.3 Deployment topology

Compose runs three services behind one origin:

- `web` (nginx): serves the Angular build at `/`, proxies `/api/` to `api:8000`, applies caching and security headers.
- `api` (Uvicorn/Gunicorn): FastAPI, runs `alembic upgrade head` at startup.
- `db` (PostgreSQL): named volume, healthcheck.

Because the SPA and API share an origin, refresh cookies are first-party, CORS is irrelevant in production, and CSP stays simple. During local Angular development the dev-server proxy does the same job; the CORS allowlist exists only for direct API tooling.

### 1.4 Cross-cutting

| Concern | Approach |
|---|---|
| Config | `pydantic-settings`, environment variables, fail-fast validation on boot |
| DB session | One `AsyncSession` per request, closed in a dependency finalizer |
| Money | `int` minor units in schemas; helpers render decimals only at the edge |
| Time | UTC instants in `timestamptz`; business dates as `date`; month math in user tz |
| Logging | JSON lines: `request_id`, `method`, `path`, `status`, `duration_ms`, `user_id` (or null) |
| Errors | Typed `DomainError` subclasses mapped to one envelope |
| Rate limits | In-process token buckets keyed by route + identity; configuration-driven |
| Docs | OpenAPI generated at `/api/v1/openapi.json`; Swagger UI enabled outside production |

---

## 2. Conventions

| Topic | Rule |
|---|---|
| Base path | `/api/v1` (health endpoints live at `/health/*`, outside the version) |
| Content type | `application/json; charset=utf-8`, except CSV export (`text/csv`) and import upload (`multipart/form-data`) |
| Field naming | `snake_case` in both directions |
| IDs | UUID v4 strings |
| Money | Positive integer **minor units** (`amount_minor: 1250` = 12.50). Direction comes from `kind`, never from the sign. |
| Currency | Not repeated per amount; the user's `base_currency` applies to the whole workspace. |
| Business dates | `YYYY-MM-DD` |
| Instants | RFC 3339 UTC, `2026-12-13T18:22:31Z` |
| Months | `YYYY-MM` for dashboard and budget endpoints |
| Booleans | JSON `true`/`false` |
| Nullability | Nullable response fields are present with `null`, never omitted, so TypeScript types are exact |
| Unknown request fields | Rejected (`422 validation_error`) to catch client/schema drift early |
| Idempotency | Deletes, restores, logout, and import commit are idempotent by contract |
| Request size | 1 MB JSON; 5 MB multipart; 20 000 CSV rows |
| Pagination | `page` / `page_size` (default 25, max 100) plus `meta` |
| Filtering | Repeated query parameters (`?account_id=a&account_id=b`); AND across parameter types, OR within one type |
| Sorting | Whitelisted `sort` values, default `-date` |
| Timestamps in responses | `created_at` / `updated_at` for every mutable resource |

### 2.1 Headers

| Header | Direction | Purpose |
|---|---|---|
| `Authorization: Bearer <jwt>` | request | Access token |
| `Set-Cookie: __Secure-ledgerly_refresh=…` | response | Refresh token (production flags) |
| `X-Request-ID` | response | Correlation ID; also included in error bodies |
| `Retry-After` | response | Present on 429 and 503 |
| `Content-Disposition` | response | CSV filename |
| `Cache-Control: no-store` | response | All authenticated JSON responses |

### 2.2 Error envelope

```json
{
  "error": {
    "code": "validation_error",
    "message": "Request validation failed.",
    "details": [
      {"field": "amount_minor", "code": "greater_than", "message": "must be greater than 0"}
    ],
    "request_id": "0b6f0f1e-8f52-4a63-9f2f-2f2b1f4a9c11"
  }
}
```

`details` is optional for non-validation errors. `message` is human-readable, safe to display, and stable enough to test; `code` is the contract.

| HTTP | Codes |
|---|---|
| 400 | `bad_request`, `invalid_mapping` |
| 401 | `invalid_credentials`, `invalid_token`, `token_expired`, `token_reuse`, `session_revoked` |
| 403 | `forbidden`, `origin_not_allowed` |
| 404 | `not_found` |
| 405 | `method_not_allowed` |
| 409 | `email_taken`, `duplicate_category`, `duplicate_tag`, `currency_locked`, `account_not_empty`, `goal_has_contributions`, `import_already_committed`, `state_conflict` |
| 413 | `payload_too_large` |
| 415 | `unsupported_media_type` |
| 422 | `validation_error`, `import_not_mapped`, `export_too_large` |
| 429 | `rate_limited` |
| 500 | `internal_error` (no stack traces, no SQL) |
| 503 | `service_unavailable` |

FastAPI's default 422 body is replaced by the envelope above via an exception handler; `details[].field` uses dot notation (`tags.0`).

---

## 3. Authentication and session design

### 3.1 Tokens

**Access token** — JWT, HS256, 15 minutes.

```json
{
  "iss": "ledgerly-api",
  "aud": "ledgerly-web",
  "sub": "7b0f3a9e-2c4d-4e7a-9b1c-5d6e7f8a9b0c",
  "typ": "access",
  "jti": "4b7c2d1e-0a9f-4f3e-8d6c-1a2b3c4d5e6f",
  "iat": 1765641600,
  "exp": 1765642500
}
```

The SPA keeps it in memory only (never `localStorage`), attaches it through a functional interceptor, and silently refreshes on 401. On bootstrap it calls `/auth/refresh` once to restore the session; a failure routes to login.

**Refresh token** — 32 random bytes, base64url, opaque to the client, stored server-side only as SHA-256. Delivered as a cookie:

```
__Secure-ledgerly_refresh=<opaque>; HttpOnly; Secure; SameSite=Lax;
Path=/api/v1/auth; Max-Age=604800
```

Local development drops `Secure` and the `__Secure-` prefix (config-driven); everything else is identical.

### 3.2 Rotation, families, reuse detection

```mermaid
sequenceDiagram
    autonumber
    participant Tab as SPA tab
    participant API
    participant DB
    Tab->>API: POST /auth/refresh (cookie)
    API->>DB: SELECT refresh_tokens WHERE token_hash = sha256(cookie)
    alt not found or expired
        API-->>Tab: 401 invalid_token / token_expired
    else revoked within grace window
        API-->>Tab: 200 access token (cookie untouched)
    else revoked (reuse)
        API->>DB: revoke entire family
        API-->>Tab: 401 token_reuse
    else valid
        API->>DB: mark revoked, insert successor (same family)
        API-->>Tab: 200 access token + new cookie
    end
```

- **Family:** every login/registration starts a family (`family_id`); each rotation adds a successor and points `replaced_by_id` at it.
- **Reuse:** presenting an already-rotated token after the grace window is treated as theft → the family is revoked, cookie cleared, 401 `token_reuse`.
- **Grace window (10 s):** concurrent refreshes from multiple tabs are normal. A rotated token presented within 10 s of its rotation returns a fresh access token **without** setting a cookie (the browser already holds the shared successor). The SPA additionally serializes refreshes through a single-flight queue, so the server path is a safety net, not the primary defense.
- **Absolute lifetime:** 30 days per family, computed as `now − min(issued_at) WHERE family_id = …`; rotation past it returns 401 and revokes the family.
- **Revocation:** logout revokes the presented token's family; logout-all revokes every active token for the user. Access tokens remain valid until expiry (≤ 15 min) — documented in the SRS and in the UI copy.

### 3.3 Auth endpoints

| Method | Path | Auth | Body / params | Success |
|---|---|---|---|---|
| POST | `/auth/register` | public | name, email, password, currency, timezone | 201 user + access token + cookie |
| POST | `/auth/login` | public, rate limited | email, password | 200 access token + cookie |
| POST | `/auth/refresh` | refresh cookie + Origin | — | 200 access token (+ rotated cookie) |
| POST | `/auth/logout` | refresh cookie optional | — | 204, cookie cleared |
| POST | `/auth/logout-all` | bearer | — | 204 |
| GET | `/users/me` | bearer | — | 200 user |
| PATCH | `/users/me` | bearer | display_name?, timezone?, base_currency? | 200 user |
| POST | `/users/me/password` | bearer | current_password, new_password | 204 |
| DELETE | `/users/me` | bearer | password | 204 |

**Register request**

```json
{
  "display_name": "Maya Chen",
  "email": "maya@example.com",
  "password": "correct-horse-battery-1",
  "base_currency": "USD",
  "timezone": "America/New_York"
}
```

**Register / login response**

```json
{
  "user": {
    "id": "7b0f3a9e-2c4d-4e7a-9b1c-5d6e7f8a9b0c",
    "email": "maya@example.com",
    "display_name": "Maya Chen",
    "base_currency": "USD",
    "timezone": "America/New_York",
    "has_financial_data": false,
    "created_at": "2026-12-13T18:22:31Z"
  },
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9…",
  "token_type": "bearer",
  "expires_in": 900
}
```

`has_financial_data` drives the currency-lock UI without an extra call. It is computed from the existence of any account, budget, or goal (a transaction always implies an account).

**Change currency** returns `409 currency_locked` once the user has any account, budget, or goal. The check is a single `EXISTS` union over those tables, matching the `has_financial_data` flag.

**Password change:** verifies the current password, revokes all refresh families except the caller's, and returns 204. The caller's access token remains valid for its remaining lifetime.

---

## 4. Endpoint catalog

All paths are prefixed with `/api/v1` unless noted.

| # | Method | Path | Purpose | Auth | Success |
|---|---|---|---|---|---|
| 1 | POST | `/auth/register` | Create account + seed categories | — | 201 |
| 2 | POST | `/auth/login` | Obtain tokens | — | 200 |
| 3 | POST | `/auth/refresh` | Rotate refresh, mint access | cookie | 200 |
| 4 | POST | `/auth/logout` | Revoke current family | cookie | 204 |
| 5 | POST | `/auth/logout-all` | Revoke every family | bearer | 204 |
| 6 | GET | `/users/me` | Current profile | bearer | 200 |
| 7 | PATCH | `/users/me` | Update profile | bearer | 200 |
| 8 | POST | `/users/me/password` | Change password | bearer | 204 |
| 9 | DELETE | `/users/me` | Delete account and data | bearer | 204 |
| 10 | GET | `/accounts` | List with computed balances | bearer | 200 |
| 11 | POST | `/accounts` | Create account | bearer | 201 |
| 12 | GET | `/accounts/{id}` | Account detail | bearer | 200 |
| 13 | PATCH | `/accounts/{id}` | Rename/recolor/type | bearer | 200 |
| 14 | POST | `/accounts/{id}/archive` | Archive | bearer | 200 |
| 15 | POST | `/accounts/{id}/unarchive` | Unarchive | bearer | 200 |
| 16 | DELETE | `/accounts/{id}` | Hard delete if unused | bearer | 204 |
| 17 | GET | `/categories` | List by kind | bearer | 200 |
| 18 | POST | `/categories` | Create | bearer | 201 |
| 19 | PATCH | `/categories/{id}` | Rename/recolor/reorder | bearer | 200 |
| 20 | POST | `/categories/{id}/archive` | Archive | bearer | 200 |
| 21 | POST | `/categories/{id}/unarchive` | Unarchive | bearer | 200 |
| 22 | GET | `/tags` | List tags | bearer | 200 |
| 23 | POST | `/tags` | Create tag | bearer | 201 |
| 24 | DELETE | `/tags/{id}` | Delete tag, detach | bearer | 204 |
| 25 | GET | `/transactions` | Filter, sort, paginate + totals | bearer | 200 |
| 26 | POST | `/transactions` | Create | bearer | 201 |
| 27 | GET | `/transactions/{id}` | Detail | bearer | 200 |
| 28 | PATCH | `/transactions/{id}` | Update | bearer | 200 |
| 29 | DELETE | `/transactions/{id}` | Soft delete | bearer | 200 |
| 30 | POST | `/transactions/{id}/restore` | Undo delete | bearer | 200 |
| 31 | GET | `/analytics/dashboard` | KPIs + 12-month series + breakdown | bearer | 200 |
| 32 | GET | `/analytics/report` | Filtered summary, series, comparison | bearer | 200 |
| 33 | GET | `/budgets` | Month limits with spent/remaining | bearer | 200 |
| 34 | POST | `/budgets` | Upsert a limit | bearer | 200/201 |
| 35 | DELETE | `/budgets/{id}` | Remove a limit | bearer | 204 |
| 36 | GET | `/budgets/suggestions` | Trailing 3-month averages | bearer | 200 |
| 37 | GET | `/goals` | List with progress | bearer | 200 |
| 38 | POST | `/goals` | Create | bearer | 201 |
| 39 | GET | `/goals/{id}` | Detail + contributions | bearer | 200 |
| 40 | PATCH | `/goals/{id}` | Update target/name/deadline/note | bearer | 200 |
| 41 | POST | `/goals/{id}/archive` | Archive | bearer | 200 |
| 42 | DELETE | `/goals/{id}` | Delete if no contributions | bearer | 204 |
| 43 | POST | `/goals/{id}/contributions` | Add contribution | bearer | 201 |
| 44 | PATCH | `/goals/{id}/contributions/{cid}` | Edit contribution | bearer | 200 |
| 45 | DELETE | `/goals/{id}/contributions/{cid}` | Soft delete contribution | bearer | 200 |
| 46 | POST | `/imports` | Upload + analyze | bearer | 201 |
| 47 | GET | `/imports` | Import history | bearer | 200 |
| 48 | GET | `/imports/{id}` | Batch detail + rows | bearer | 200 |
| 49 | PUT | `/imports/{id}/mapping` | Validate mapping over all rows | bearer | 200 |
| 50 | POST | `/imports/{id}/commit` | Import valid rows | bearer | 200 |
| 51 | POST | `/imports/{id}/undo` | Soft-delete imported rows | bearer | 200 |
| 52 | GET | `/exports/transactions.csv` | Filtered CSV stream | bearer | 200 CSV |
| 53 | GET | `/health/live` | Liveness (no prefix) | — | 200 |
| 54 | GET | `/health/ready` | Readiness incl. DB (no prefix) | — | 200/503 |

Health endpoints are intentionally unauthenticated and excluded from the version prefix so infrastructure probes never depend on API evolution.

---

## 5. Resource shapes

### 5.1 Account

```json
{
  "id": "1f4a2b3c-5d6e-4f70-8a9b-0c1d2e3f4a5b",
  "name": "Everyday Checking",
  "type": "checking",
  "currency": "USD",
  "opening_balance_minor": 420000,
  "balance_minor": 512345,
  "color": "#4F46E5",
  "is_archived": false,
  "created_at": "2025-10-02T13:04:11Z",
  "updated_at": "2026-12-01T09:15:02Z"
}
```

`balance_minor` is computed (opening + income − expenses, excluding soft-deleted). For `credit_card`, a negative value means owed; the API does not invert the sign.

### 5.2 Category and Tag

```json
{"id":"9c8d7e6f-5a4b-4c3d-8e2f-1a0b9c8d7e6f","name":"Groceries","kind":"expense","color":"#0E9384","icon":"cart","is_system":true,"is_archived":false,"sort_order":2,"created_at":"…","updated_at":"…"}
```

```json
{"id":"3d2c1b0a-9f8e-4d7c-6b5a-4f3e2d1c0b9a","name":"vacation","color":"#D97706","created_at":"…"}
```

### 5.3 Transaction (read model)

```json
{
  "id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d",
  "transaction_date": "2026-12-11",
  "kind": "expense",
  "amount_minor": 8421,
  "description": "Whole Foods Market",
  "notes": "Weekly shop",
  "account": {"id": "1f4a…", "name": "Everyday Checking", "type": "checking"},
  "category": {"id": "9c8d…", "name": "Groceries", "color": "#0E9384", "is_archived": false},
  "tags": [{"id": "3d2c…", "name": "vacation", "color": "#D97706"}],
  "created_at": "2026-12-11T22:09:44Z",
  "updated_at": "2026-12-11T22:09:44Z"
}
```

`kind` is derived server-side from the category; clients never send it.

---

## 6. Endpoint details

### 6.1 Transactions

**Create**

```json
{
  "account_id": "1f4a2b3c-5d6e-4f70-8a9b-0c1d2e3f4a5b",
  "category_id": "9c8d7e6f-5a4b-4c3d-8e2f-1a0b9c8d7e6f",
  "amount_minor": 8421,
  "transaction_date": "2026-12-11",
  "description": "Whole Foods Market",
  "notes": "Weekly shop",
  "tag_ids": ["3d2c1b0a-9f8e-4d7c-6b5a-4f3e2d1c0b9a"]
}
```

Server behavior: validate account is live and owned; validate category is live, owned, and its kind becomes `kind`; validate amount; reject future dates beyond today in the user's timezone; upsert tag links in the same transaction. Response `201` with the read model.

**Update semantics** — `PATCH` accepts any subset of `account_id`, `category_id`, `amount_minor`, `transaction_date`, `description`, `notes`, `tag_ids`. `tag_ids` replaces the full set. Changing `category_id` recomputes `kind` in the same statement. `null` is rejected for required fields; `notes: null` clears notes.

**List filters**

| Param | Type | Default | Notes |
|---|---|---|---|
| `date_from` | date | first day of current month (user tz) | inclusive |
| `date_to` | date | first day of next month | **exclusive** |
| `account_id` | uuid, repeatable | all | OR within |
| `category_id` | uuid, repeatable | all | OR within |
| `kind` | `income`\|`expense` | all | redundant with category filter, kept for cheap UI toggles |
| `tag_id` | uuid, repeatable | all | match any selected tag |
| `q` | string ≤ 100 | — | case-insensitive substring over description + notes |
| `min_amount_minor` / `max_amount_minor` | int | — | inclusive |
| `sort` | enum | `-date` | `date`\|`-date`\|`amount`\|`-amount`\|`created`\|`-created` (tiebreak by `id`) |
| `page` / `page_size` | int | 1 / 25 | `page_size` ≤ 100 |

**List response**

```json
{
  "items": [ /* TransactionRead */ ],
  "meta": {"page": 1, "page_size": 25, "total": 312, "total_pages": 13},
  "totals": {"count": 312, "income_minor": 620000, "expense_minor": 413750, "net_minor": 206250}
}
```

`totals` always describes the **whole filtered set**, independent of pagination — the list header and export preview stay consistent.

**Delete / restore**

`DELETE /transactions/{id}` returns `200`:

```json
{"id": "a1b2…", "deleted_at": "2026-12-13T19:02:11Z", "undo_expires_at": "2026-12-13T19:02:21Z"}
```

Repeating the delete returns the same body (idempotent). `POST /transactions/{id}/restore` sets `deleted_at = null` and returns the read model; restoring a live row is a no-op `200`. The `undo_expires_at` value is advisory for the toast UI; the restore endpoint itself does not expire.

**Cross-tenant behavior:** every lookup uses `(id, user_id)`. A valid UUID belonging to another user is indistinguishable from a missing row → `404 not_found`.

### 6.2 Dashboard

`GET /analytics/dashboard?month=2026-12`

```json
{
  "month": "2026-12",
  "currency": "USD",
  "period": {"from": "2026-12-01", "to": "2027-01-01"},
  "kpis": {
    "income_minor": 620000,
    "expense_minor": 413750,
    "net_minor": 206250,
    "savings_rate": 0.3327,
    "transaction_count": 52,
    "deltas": {
      "income_pct": 0.0432,
      "expense_pct": -0.0811,
      "net_pct": 0.3871,
      "savings_rate_pp": 0.0891
    }
  },
  "cashflow": [
    {"month": "2026-01", "income_minor": 590000, "expense_minor": 488210, "net_minor": 101790},
    {"month": "2026-02", "income_minor": 590000, "expense_minor": 502140, "net_minor": 87860}
  ],
  "by_category": [
    {"category_id": "…", "name": "Housing",    "color": "#4F46E5", "is_archived": false, "spent_minor": 180000, "share": 0.4350, "transaction_count": 1,  "average_minor": 180000},
    {"category_id": "…", "name": "Groceries",  "color": "#0E9384", "is_archived": false, "spent_minor": 84210,  "share": 0.2036, "transaction_count": 11, "average_minor": 7655},
    {"category_id": "…", "name": "Dining",     "color": "#D97706", "is_archived": false, "spent_minor": 61200,  "share": 0.1479, "transaction_count": 9,  "average_minor": 6800},
    {"category_id": "…", "name": "Transport",  "color": "#BE123C", "is_archived": false, "spent_minor": 45340,  "share": 0.1096, "transaction_count": 14, "average_minor": 3239},
    {"category_id": "…", "name": "Utilities",  "color": "#0369A1", "is_archived": false, "spent_minor": 30000,  "share": 0.0725, "transaction_count": 3,  "average_minor": 10000},
    {"category_id": "…", "name": "Other",      "color": "#64748B", "is_archived": false, "spent_minor": 13000,  "share": 0.0314, "transaction_count": 9,  "average_minor": 1444}
  ],
  "generated_at": "2026-12-13T19:04:02Z"
}
```

- `savings_rate` is a fraction in `[0, 1]`, `null` when income is 0. Deltas are fractions; `savings_rate_pp` is a percentage-point delta. Any delta whose baseline is 0 is `null`.
- `cashflow` always contains exactly 12 entries ending at `month`, zero-filled.
- `by_category` lists expense categories only, descending by spend.
- The SPA issues this one request per dashboard render (plus auth).
- The `cashflow` and `by_category` arrays are shortened here for readability; a real response always returns 12 cash-flow months and every expense category with spend.

### 6.3 Analytics report

`GET /analytics/report?date_from=2026-10-01&date_to=2027-01-01&compare=previous_period&account_id=…`

| Param | Notes |
|---|---|
| `date_from`, `date_to` | required, half-open range, max 366 days |
| `compare` | `previous_period` (default), `previous_month`, `none` |
| `account_id`, `category_id`, `tag_id` | repeatable |
| `kind` | optional |
| `q`, `min_amount_minor`, `max_amount_minor` | same semantics as list |

```json
{
  "range": {"from": "2026-10-01", "to": "2027-01-01"},
  "comparison_range": {"from": "2026-07-01", "to": "2026-10-01"},
  "currency": "USD",
  "summary": {
    "income_minor": 1860000,
    "expense_minor": 1284310,
    "net_minor": 575690,
    "savings_rate": 0.3095,
    "transaction_count": 141,
    "expense_transaction_count": 132,
    "average_expense_minor": 9730
  },
  "series": [
    {"month": "2026-10", "income_minor": 620000, "expense_minor": 430210, "net_minor": 189790},
    {"month": "2026-11", "income_minor": 620000, "expense_minor": 440350, "net_minor": 179650}
  ],
  "by_category": [
    {"category_id": "…", "name": "Housing", "color": "#4F46E5", "is_archived": false,
     "current_minor": 540000, "previous_minor": 540000, "delta_minor": 0, "delta_pct": 0.0,
     "share": 0.4205, "transaction_count": 3, "average_minor": 180000},
    {"category_id": "…", "name": "Groceries", "color": "#0E9384", "is_archived": false,
     "current_minor": 242110, "previous_minor": 268400, "delta_minor": -26290, "delta_pct": -0.0979,
     "share": 0.1885, "transaction_count": 33, "average_minor": 7337}
  ],
  "generated_at": "2026-12-13T19:07:44Z"
}
```

`series` is zero-filled across the range; `by_category` uses the current range and is `[]` when empty; `comparison_range` is `null` when `compare=none`; per-category `previous_*`/`delta_*` are `null` when comparison is disabled; `delta_pct` is `null` when the previous value is 0. `average_expense_minor` divides total expenses by `expense_transaction_count`, not by all transactions. With `kind=income`, `by_category` breaks down income categories (share of income) instead of expenses. `top_transactions` returns the 10 largest transactions in the filtered set, amount descending.

The `series` and `by_category` arrays are shortened here; the real response returns one series entry per month in the range and one row per expense category.

Range semantics are enforced in the service: `date_to` is exclusive; the maximum span is 366 days (`422` otherwise); `compare=previous_month` is only valid when the range aligns to whole months.

### 6.4 Budgets

`GET /budgets?month=2026-12`

```json
{
  "month": "2026-12",
  "currency": "USD",
  "summary": {"budgeted_minor": 465000, "spent_minor": 322530, "remaining_minor": 142470},
  "items": [
    {"id": "b1…", "category_id": "…", "category_name": "Groceries", "category_color": "#0E9384",
     "is_archived": false, "limit_minor": 90000, "spent_minor": 84210,
     "remaining_minor": 5790, "used_pct": 0.9357, "overspent": false},
    {"id": "b2…", "category_id": "…", "category_name": "Dining", "category_color": "#D97706",
     "is_archived": false, "limit_minor": 50000, "spent_minor": 61200,
     "remaining_minor": -11200, "used_pct": 1.224, "overspent": true}
  ],
  "generated_at": "…"
}
```

**Upsert** — `POST /budgets` (no id in path; the natural key is category + month):

```json
{"category_id": "9c8d…", "month": "2026-12", "limit_minor": 90000}
```

`201` when created, `200` when updated. Income categories → `422`; unknown/foreign category → `404`.

**Suggestions** — `GET /budgets/suggestions?month=2026-12` returns trailing three full months (Sep–Nov) averages per expense category:

```json
{"items": [{"category_id": "…", "name": "Groceries", "average_minor": 78330, "suggested_limit_minor": 80000, "months_considered": 3}]}
```

Suggestion rule: average of the category's totals over the three full months, counting empty months as zero, rounded up to the nearest 100 minor units. Deterministic and explained in the UI.

Only two budgeted categories are shown above; `summary` covers every limit for the requested month.

### 6.5 Goals

```json
{
  "id": "c1d2e3f4-a5b6-4c7d-8e9f-0a1b2c3d4e5f",
  "name": "Japan trip",
  "target_minor": 450000,
  "contributed_minor": 128000,
  "remaining_minor": 322000,
  "progress": 0.2844,
  "status": "active",
  "pace": "on_track",
  "deadline": "2027-08-01",
  "note": "Flights + 10 days",
  "contribution_count": 3,
  "contributions": [
    {"id": "…", "amount_minor": 50000, "contributed_on": "2026-11-01", "note": "November transfer", "created_at": "…"}
  ],
  "created_at": "…",
  "updated_at": "…"
}
```

- `progress` is capped at 1.0 for display; overflow is visible via `contributed_minor − target_minor`.
- `status` is derived per response: `archived` when the persisted lifecycle status is archived; otherwise `achieved` when `contributed_minor ≥ target_minor`; otherwise `active`. Users never set `achieved` directly.
- `pace`: `achieved` | `on_track` | `behind` | `no_deadline`, computed from elapsed calendar time in the user's timezone (`progress ≥ elapsed_ratio` ⇒ on track). Purely presentational; no stored field.
- `GET /goals` omits the `contributions` array and excludes archived goals unless `include_archived=true`; `GET /goals/{id}` includes the latest 50 contributions.
- Only one contribution is shown here for brevity.

### 6.6 CSV import

```mermaid
sequenceDiagram
    autonumber
    participant UI as Import wizard
    participant API
    participant DB
    UI->>API: POST /imports (file, account_id)
    API->>DB: insert batch (analyzed) + rows (raw/normalized where mappable)
    API-->>UI: detected encoding/delimiter/header, columns, suggested mapping, 20-row preview
    UI->>API: PUT /imports/{id}/mapping
    API->>DB: re-normalize all rows -> valid/invalid/duplicate
    API-->>UI: counts + preview + mapping warnings
    UI->>API: POST /imports/{id}/commit
    API->>DB: one transaction: insert valid rows, mark rows imported, batch committed
    API-->>UI: final counts + status committed
```

**Upload** — `POST /imports`, `multipart/form-data`:

| Field | Type | Notes |
|---|---|---|
| `file` | binary | `.csv` / `.txt`, ≤ 5 MB, ≤ 20 000 data rows |
| `account_id` | uuid | must be owned and live |
| `encoding` | string? | override detection (`utf-8`, `utf-16`, `windows-1252`) |
| `delimiter` | string? | override detection (`,`, `;`, `\t`) |

Response `201`:

```json
{
  "id": "d1e2f3a4-b5c6-4d7e-8f9a-0b1c2d3e4f5a",
  "status": "analyzed",
  "account": {"id": "1f4a…", "name": "Everyday Checking"},
  "filename": "chase-oct-dec-2026.csv",
  "file_sha256": "9f2c…",
  "detected": {"encoding": "utf-8", "delimiter": ",", "has_header": true,
               "columns": ["Date", "Description", "Amount", "Balance"]},
  "suggested_mapping": {
    "date": "Date", "description": "Description", "amount": "Amount",
    "date_format": "MM/DD/YYYY", "decimal_separator": ".",
    "sign_convention": "signed"
  },
  "row_count": 142,
  "preview": [
    {"row_number": 1, "status": "valid", "date": "2026-10-01", "description": "WHOLE FOODS #1023",
     "amount_minor": 8421, "kind": "expense", "category_name": null, "duplicate": false, "errors": []},
    {"row_number": 2, "status": "invalid", "date": null, "description": "PAYMENT THANK YOU",
     "amount_minor": null, "kind": null, "category_name": null, "duplicate": false,
     "errors": [{"field": "date", "code": "invalid_date", "message": "Does not match MM/DD/YYYY"}]}
  ],
  "created_at": "2026-12-13T19:20:00Z"
}
```

**Mapping** — `PUT /imports/{id}/mapping`:

```json
{
  "date": "Date",
  "description": "Description",
  "amount": "Amount",
  "debit": null,
  "credit": null,
  "category": null,
  "date_format": "MM/DD/YYYY",
  "decimal_separator": ".",
  "sign_convention": "signed",
  "default_category_id": "…"
}
```

`sign_convention` ∈ `signed` | `debit_credit` | `negative_is_expense`. Exactly one of (`amount`) or (`debit` and `credit`) must be provided. `default_category_id` is used when no category column is mapped; if omitted, the seeded *Other* category is used. Response `200` includes `row_count`, `valid_count`, `invalid_count`, `duplicate_count`, `preview`, and `warnings` (e.g. "Column `Balance` ignored").

Re-validating an already-committed batch → `409 state_conflict`.

**Commit** — `POST /imports/{id}/commit` with no body. Behavior:

1. Requires status `mapped` (`422 import_not_mapped` otherwise); repeating a successful commit → `409 import_already_committed`.
2. In one DB transaction: insert every valid, non-duplicate row as a `transaction` with `import_fingerprint` and `import_batch_id`; mark those rows `imported`; store counts; set `committed_at`, status `committed`.
3. Duplicate detection is both pre-computed and enforced by the partial unique index; a concurrent duplicate becomes a skipped duplicate, never a 500.
4. Invalid rows are **skipped by design and reported**; the transaction only rolls back on unexpected failures, satisfying the atomicity requirement without discarding valid rows.

Response `200`:

```json
{"id": "d1e2…", "status": "committed", "row_count": 142, "imported_count": 131,
 "duplicate_count": 8, "error_count": 3, "committed_at": "2026-12-13T19:24:10Z", "undone_at": null}
```

**Undo** — `POST /imports/{id}/undo` soft-deletes all transactions of the batch, clears their `import_fingerprint` values (so a corrected file can be re-imported), and sets `undone_at`. Duplicate protection remains active for all committed batches. `409 state_conflict` when not committed or already undone. Response `200` with the batch and `undone_count`.

**Detail** — `GET /imports/{id}?rows_page=1&rows_page_size=50` pages the batch's import rows with their raw error details for the audit view.

**Limits and errors:** non-CSV content type → `415`; > 5 MB → `413 payload_too_large`; > 20 000 rows → `422 validation_error`; unrecognizable file (< 2 columns or unparseable header) → `422` with `details.field = "file"`.

### 6.7 CSV export

`GET /exports/transactions.csv` accepts the same filters as `GET /transactions` (all of them, no pagination).

| Property | Value |
|---|---|
| Content type | `text/csv; charset=utf-8` |
| Encoding | UTF-8 with BOM (Excel compatibility) |
| Line ending | CRLF |
| Quoting | RFC 4180; fields containing `,` `"` or newlines are quoted; `"` escaped as `""` |
| Filename | `ledgerly-transactions-2026-10-01-2026-12-31.csv` |
| Row cap | 50 000 → `422 export_too_large` |
| Columns | `transaction_id,date,account,category,kind,amount,currency,description,notes,tags` |
| Amount format | Decimal string with `.` and two fraction digits (`8421` → `84.21`) |
| Formulae | Any cell beginning with `= + - @` is prefixed with `'` (spreadsheet injection defense) |
| Streaming | Rows are yielded in chunks; no response buffering of the full file |

Sort order is `date desc, id desc`; exports ignore `page`/`page_size` intentionally so the file always matches the filtered total.

### 6.8 Health

| Endpoint | Response |
|---|---|
| `GET /health/live` | `200 {"status":"ok","version":"1.2.0"}` |
| `GET /health/ready` | `200 {"status":"ok","checks":{"database":"up"}}` or `503 {"status":"degraded","checks":{"database":"down"}}` |

Readiness runs `SELECT 1` with a 2-second timeout. Both are excluded from auth, rate limiting, and access logs at info level.

---

## 7. Validation rules

| Field | Rule | On failure |
|---|---|---|
| `email` | RFC-compliant, ≤ 254, lowercased before storage | 422 `validation_error` |
| `password` | 10–128 chars, not all digits, not in common-password list | 422 field `password` |
| `display_name` | 1–80, trimmed, no control characters | 422 |
| `base_currency` | ISO 4217 from the allowed list; locked once accounts exist | 422 / 409 `currency_locked` |
| `timezone` | valid IANA name via `zoneinfo` | 422 |
| `account.name` | 1–80, unique among active accounts (case-insensitive) | 409 `state_conflict` |
| `account.opening_balance_minor` | −10¹⁵ … 10¹⁵ | 422 |
| `category.name` | 1–60, unique per kind among active | 409 `duplicate_category` |
| `transaction.amount_minor` | 1 … 10¹⁵ | 422 |
| `transaction.transaction_date` | not after today in user tz | 422 |
| `transaction.description` | 1–200 after trim | 422 |
| `transaction.notes` | ≤ 2000 | 422 |
| `tag_ids` | ≤ 10, all owned | 422 / 404 |
| `budget.limit_minor` | 1 … 10¹⁵ | 422 |
| `budget.month` | `YYYY-MM` | 422 |
| `goal.target_minor` | 1 … 10¹⁵ | 422 |
| `contribution.amount_minor` | 1 … 10¹⁵ | 422 |
| `import.file` | `.csv`/`.txt`, ≤ 5 MB, ≤ 20 000 rows | 415 / 413 / 422 |
| `page_size` | 1–100 | 422 |

Pydantic models use `extra="forbid"` and trimmed strings; the service layer adds ownership, state, and uniqueness checks. Validation errors are aggregated and returned in one response — the UI can highlight every bad field at once.

---

## 8. Rate limiting and quotas

| Scope | Limit | Key |
|---|---|---|
| Login | 5 / minute | email + IP |
| Register | 3 / hour | IP |
| Refresh | 30 / minute | user |
| Password change / account delete | 5 / hour | user |
| Import upload/commit | 10 / hour | user |
| CSV export | 10 / hour | user |
| Everything else | 300 / minute | user (600 anonymous / IP) |

Implementation: in-process token buckets (single API instance in Compose). Responses include `Retry-After`; the SPA surfaces a non-blocking message. The limitation (per-process state) is documented in the README and the roadmap lists Redis as the post-v1 path.

---

## 9. Security controls in the API

| Control | Implementation |
|---|---|
| Tenant isolation | Repository methods require `user_id`; lookups by `(id, user_id)`; cross-tenant → 404 |
| Password storage | Argon2id, parameters in config, rehash-on-login when parameters change |
| Token theft | Refresh rotation + reuse detection + family revocation + 10 s grace |
| XSS token exposure | No tokens in `localStorage`; HttpOnly refresh cookie; access token memory-only |
| CSRF | `SameSite=Lax` scoped cookie + Origin validation on refresh/logout + no state-changing GETs |
| Clickjacking | `frame-ancestors 'none'` / `X-Frame-Options: DENY` |
| Injection | Parameterized SQL only; no dynamic SQL string interpolation |
| CSV injection | Formula prefix neutralization on export |
| Enumeration | Generic login errors; 404 for foreign IDs; constant-ish response timing on login |
| DoS | Body-size limits, row caps, page caps, rate limits, `statement_timeout` |
| Secrets | Environment only; startup validation rejects weak/missing `JWT_SECRET` outside tests |
| PII in logs | Email hashed; bodies, tokens, and amounts never logged |

Test coverage required for: cross-tenant access on every resource, refresh reuse, grace window, rate-limit thresholds, CSV injection escaping, and account-deletion cascade.

---

## 10. OpenAPI and contract management

- FastAPI generates the schema from Pydantic models; response models are declared explicitly so OpenAPI never degrades to `{}`.
- `GET /api/v1/openapi.json` is always available; Swagger UI at `/api/v1/docs` only when `ENVIRONMENT != production`.
- A `scripts/export_openapi.py` writes `docs/api/openapi.json`; CI regenerates it and fails on a non-empty diff (`openapi-drift`).
- Every endpoint declares `summary`, `description`, response codes, and at least one example; examples double as documentation for reviewers.
- Error responses are documented via a shared `ErrorEnvelope` component.
- Breaking changes require `/api/v2`; additive fields are allowed within v1 because the SPA types are generated/checked against the schema.

---

## 11. Observability contract

```json
{"ts":"2026-12-13T19:24:10.412Z","level":"info","request_id":"0b6f…","method":"POST",
 "path":"/api/v1/transactions","status":201,"duration_ms":38.4,"user_id":"7b0f…"}
```

- Request ID is generated at the edge, returned in the body of errors, and included in `X-Request-ID`.
- Errors at `warning` (4xx) or `error` (5xx) include `code` and `route`, never payloads.
- Slow-query logging at `> 200 ms` with the sanitized statement and parameter count.
- Startup log lists: environment, version, migration head, feature flags, database host (no credentials).
- Frontend surfaces the request ID on error toast details for support.

---

*End of API architecture. Delivery sequencing and quality gates: `04-roadmap.md`.*
