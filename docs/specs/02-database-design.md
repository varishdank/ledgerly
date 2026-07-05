# Database Design — Ledgerly Personal Finance Platform

| | |
|---|---|
| **Document** | 02 — Database Design (ERD, schema, indexes, query strategy) |
| **Database** | PostgreSQL 16+ |
| **Companion docs** | `01-srs.md`, `03-api-architecture.md`, `04-roadmap.md` |

---

## 1. Design principles

1. **Money is never floating point.** Every amount is `BIGINT` in minor units (cents), paired with an ISO 4217 currency inherited from the user. No `NUMERIC` rounding drift, no JavaScript float math.
2. **Balances are derived, not stored.** An account balance is a query over its transactions; there is no cache to corrupt. If performance ever demands a materialized balance, it becomes a documented, trigger-maintained projection — not a source of truth.
3. **Tenant isolation is structural.** Every tenant-scoped table carries `user_id`, and composite foreign keys make it impossible to attach a transaction to another user's account or category, or a tag to another user's transaction.
4. **Soft delete only where the UX needs undo.** Transactions and goal contributions are soft-deleted. Categories/accounts are archived instead (they are identity-bearing and referenced historically). Imports keep their rows after undo.
5. **Business dates are `DATE`, audit timestamps are `TIMESTAMPTZ`.** A transaction belongs to a calendar day in the user's life, not to an instant in UTC. Month boundaries are computed in the user's IANA timezone by the application.
6. **Constraints are documentation.** Uniqueness, positivity, and consistency are enforced in the database first, then given friendly messages by the API.

---

## 2. Entity–relationship diagram

```mermaid
erDiagram
    users ||--o{ refresh_tokens : issues
    users ||--o{ accounts : owns
    users ||--o{ categories : owns
    users ||--o{ tags : owns
    users ||--o{ transactions : owns
    users ||--o{ budgets : owns
    users ||--o{ savings_goals : owns
    users ||--o{ import_batches : runs

    accounts ||--o{ transactions : funds
    accounts ||--o{ import_batches : targets
    categories ||--o{ transactions : classifies
    categories ||--o{ budgets : limited_by

    transactions ||--o{ transaction_tags : labelled
    tags ||--o{ transaction_tags : labels

    savings_goals ||--o{ goal_contributions : funded_by
    import_batches ||--o{ import_rows : contains
    import_batches ||--o{ transactions : produces
```

---

## 3. Enumerated types

```sql
CREATE TYPE account_type     AS ENUM ('checking', 'savings', 'cash', 'credit_card');
CREATE TYPE category_kind    AS ENUM ('income', 'expense');
CREATE TYPE goal_status      AS ENUM ('active', 'archived');
CREATE TYPE import_status    AS ENUM ('analyzed', 'mapped', 'committed', 'failed');
CREATE TYPE import_row_status AS ENUM ('valid', 'invalid', 'duplicate', 'imported');
```

`transactions.kind` reuses `category_kind`: PostgreSQL requires both sides of the
composite FK `(category_id, kind) → categories(id, kind)` to share one enum type (see
ADR 0001). Transactions denormalize `kind` for index-friendly filtering, while
categories own the authoritative kind.

Enum values are additive-only. Removing or renaming a value requires a new type plus a column migration — documented in the migration guide.

---

## 4. Tables

### 4.1 `users`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | `uuid` | PK, `gen_random_uuid()` (built into PG 13+) |
| `email` | `text` | NOT NULL, stored lowercased, 3–254 chars, unique |
| `password_hash` | `text` | NOT NULL, Argon2id encoded string |
| `display_name` | `text` | NOT NULL, 1–80 chars |
| `base_currency` | `char(3)` | NOT NULL, `^[A-Z]{3}$`, default `USD` |
| `timezone` | `text` | NOT NULL, default `UTC`, validated against `zoneinfo` in app |
| `is_active` | `boolean` | NOT NULL, default true |
| `last_login_at` | `timestamptz` | nullable |
| `created_at` / `updated_at` | `timestamptz` | NOT NULL, default `now()` |

Also declared: `UNIQUE (id, base_currency)` — used by `accounts` to guarantee every account uses the user's base currency at the database level.

### 4.2 `refresh_tokens`

One row per issued refresh token. Rotation inserts a successor and marks the predecessor replaced; reuse detection revokes the whole family.

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, `ON DELETE CASCADE` |
| `family_id` | `uuid` | Groups a rotation chain; `logout-all` revokes by `user_id`, reuse detection by `family_id` |
| `token_hash` | `char(64)` | SHA-256 of the opaque token, unique |
| `issued_at` / `expires_at` | `timestamptz` | expiry = issued + 7 days |
| `revoked_at` | `timestamptz` | null while valid |
| `replaced_by_id` | `uuid` | FK → self, `ON DELETE SET NULL` |
| `user_agent` | `text` | truncated to 255 chars |
| `ip_hash` | `char(64)` | hashed for privacy |

### 4.3 `accounts`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, `ON DELETE CASCADE` |
| `name` | `text` | 1–80 chars |
| `type` | `account_type` | |
| `currency` | `char(3)` | Must equal `users.base_currency` (composite FK) |
| `opening_balance_minor` | `bigint` | Signed; liability accounts use a negative opening balance |
| `color` | `text` | nullable, `^#[0-9a-fA-F]{6}$` |
| `is_archived` | `boolean` | default false |
| `created_at` / `updated_at` | `timestamptz` | |

Unique: `(user_id, lower(name))` where `NOT is_archived`. Also `UNIQUE (id, user_id)` so dependent composite FKs can enforce ownership.

### 4.4 `categories`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, cascade |
| `name` | `text` | 1–60 chars |
| `kind` | `category_kind` | Immutable after insert (API rule) |
| `color` | `text` | nullable hex |
| `icon` | `text` | nullable, allow-listed icon key |
| `is_system` | `boolean` | true for seeded defaults; controls re-seed messaging only |
| `is_archived` | `boolean` | default false |
| `sort_order` | `smallint` | default 0 |
| `created_at` / `updated_at` | `timestamptz` | |

Unique: `(user_id, lower(name), kind)` where `NOT is_archived`. Also `UNIQUE (id, user_id)` and `UNIQUE (id, kind)` to support composite FKs.

### 4.5 `tags`

`id uuid PK`, `user_id uuid FK cascade`, `name text` (1–30), `color text null`, `created_at`. Unique `(user_id, lower(name))`; `UNIQUE (id, user_id)`.

### 4.6 `transactions`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, cascade |
| `account_id` | `uuid` | Composite FK → `accounts(id, user_id)` |
| `category_id` | `uuid` | Composite FK → `categories(id, user_id)` **and** `(category_id, kind)` → `categories(id, kind)` |
| `kind` | `category_kind` | Derived from the category by the service on write |
| `amount_minor` | `bigint` | `> 0` and `<= 10^15` |
| `transaction_date` | `date` | Business date in the user's calendar |
| `description` | `text` | 1–200 chars, trimmed |
| `notes` | `text` | ≤ 2000 chars, nullable |
| `import_batch_id` | `uuid` | nullable FK → `import_batches`, provenance |
| `import_fingerprint` | `char(64)` | nullable, lowercase hex; duplicate guard |
| `created_at` / `updated_at` | `timestamptz` | |
| `deleted_at` | `timestamptz` | null = live |

`UNIQUE (id, user_id)` enables composite FKs from `transaction_tags`.

### 4.7 `transaction_tags`

| Column | Type | Notes |
|---|---|---|
| `transaction_id` | `uuid` | part of PK |
| `tag_id` | `uuid` | part of PK |
| `user_id` | `uuid` | FK → `users`, cascade |
| | | `UNIQUE (transaction_id, tag_id)`; composite FKs to `transactions(id,user_id)` and `tags(id,user_id)` |

No surrogate key needed; the pair is the identity.

### 4.8 `budgets`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, cascade |
| `category_id` | `uuid` | Composite FK → `categories(id, user_id)` |
| `period_start` | `date` | First day of the month (`EXTRACT(DAY) = 1`) |
| `limit_minor` | `bigint` | `> 0` |
| `created_at` / `updated_at` | `timestamptz` | |

Unique `(user_id, category_id, period_start)`. **Expense-only rule:** enforced in the service layer (reject `kind='income'`) and covered by integration tests. A DB-level alternative exists (constant-column composite FK) but is deliberately avoided as too obscure; the API rule is documented and tested.

### 4.9 `savings_goals`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, cascade |
| `name` | `text` | 1–80 |
| `target_minor` | `bigint` | `> 0` |
| `note` | `text` | ≤ 500, nullable |
| `deadline` | `date` | nullable |
| `status` | `goal_status` | `active` by default; `archived` on user action. `achieved` is derived at read time from contributions vs target, never stored. |
| `created_at` / `updated_at` | `timestamptz` | |

`UNIQUE (id, user_id)` for contributions' composite FK.

### 4.10 `goal_contributions`

`id uuid PK`, `goal_id uuid`, `user_id uuid`, `amount_minor bigint > 0`, `contributed_on date`, `note text ≤ 500 null`, `created_at`, `updated_at`, `deleted_at`. Composite FK `(goal_id, user_id)` → `savings_goals(id, user_id)`; `user_id` is denormalized for tenant-safe queries and cascade behavior.

### 4.11 `import_batches`

| Column | Type | Notes |
|---|---|---|
| `id` | `uuid` | PK |
| `user_id` | `uuid` | FK → `users`, cascade |
| `account_id` | `uuid` | Composite FK → `accounts(id, user_id)`; **blocks hard account deletion while history exists** |
| `filename` | `text` | 1–255 |
| `content_sha256` | `char(64)` | file hash for audit |
| `status` | `import_status` | `analyzed` → `mapped` → `committed` (or `failed`) |
| `detected_columns` | `text[]` | header names as found |
| `column_mapping` | `jsonb` | validated mapping object |
| `row_count` / `imported_count` / `duplicate_count` / `error_count` | `integer` | default 0 |
| `error_message` | `text` | nullable |
| `created_at` / `updated_at` / `committed_at` | `timestamptz` | |
| `undone_at` | `timestamptz` | set on undo; the batch's transactions are soft-deleted and their fingerprints cleared |

### 4.12 `import_rows`

| Column | Type | Notes |
|---|---|---|
| `id` | `bigint` | `GENERATED ALWAYS AS IDENTITY` PK |
| `batch_id` | `uuid` | FK → `import_batches`, cascade |
| `row_number` | `integer` | 1-based CSV line (excluding header) |
| `raw` | `jsonb` | original field map |
| `normalized` | `jsonb` | parsed date/amount/description or nulls |
| `status` | `import_row_status` | |
| `errors` | `jsonb` | array of `{field, code, message}` |
| `transaction_id` | `uuid` | nullable FK → `transactions`, `ON DELETE SET NULL` |

Unique `(batch_id, row_number)`. Rows are deleted when the batch is deleted; raw file bytes are never stored.

---

## 5. DDL

> Executed as a single Alembic initial migration. `gen_random_uuid()` requires no extension on PostgreSQL 13+.

```sql
-- 0. Enums -----------------------------------------------------------------
CREATE TYPE account_type      AS ENUM ('checking','savings','cash','credit_card');
CREATE TYPE category_kind     AS ENUM ('income','expense');
CREATE TYPE goal_status       AS ENUM ('active','archived');
CREATE TYPE import_status     AS ENUM ('analyzed','mapped','committed','failed');
CREATE TYPE import_row_status AS ENUM ('valid','invalid','duplicate','imported');

-- 1. updated_at trigger ----------------------------------------------------
CREATE OR REPLACE FUNCTION set_updated_at() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at := now();
  RETURN NEW;
END;
$$;

-- 2. users -----------------------------------------------------------------
CREATE TABLE users (
  id               uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email            text NOT NULL CHECK (email = lower(email)
                        AND char_length(email) BETWEEN 3 AND 254),
  password_hash    text NOT NULL,
  display_name     text NOT NULL CHECK (char_length(btrim(display_name)) BETWEEN 1 AND 80),
  base_currency    char(3) NOT NULL DEFAULT 'USD' CHECK (base_currency ~ '^[A-Z]{3}$'),
  timezone         text NOT NULL DEFAULT 'UTC',
  is_active        boolean NOT NULL DEFAULT true,
  last_login_at    timestamptz,
  created_at       timestamptz NOT NULL DEFAULT now(),
  updated_at       timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT users_id_currency_key UNIQUE (id, base_currency)
);
CREATE UNIQUE INDEX users_email_key ON users (email);

-- 3. refresh tokens --------------------------------------------------------
CREATE TABLE refresh_tokens (
  id              uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id         uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  family_id       uuid NOT NULL,
  token_hash      char(64) NOT NULL CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  issued_at       timestamptz NOT NULL DEFAULT now(),
  expires_at      timestamptz NOT NULL,
  revoked_at      timestamptz,
  replaced_by_id  uuid REFERENCES refresh_tokens(id) ON DELETE SET NULL,
  user_agent      text,
  ip_hash         char(64)
);
CREATE UNIQUE INDEX refresh_tokens_hash_key ON refresh_tokens (token_hash);
CREATE INDEX refresh_tokens_user_active_idx ON refresh_tokens (user_id) WHERE revoked_at IS NULL;
CREATE INDEX refresh_tokens_family_idx ON refresh_tokens (family_id);

-- 4. accounts --------------------------------------------------------------
CREATE TABLE accounts (
  id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id               uuid NOT NULL,
  name                  text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 80),
  type                  account_type NOT NULL,
  currency              char(3) NOT NULL CHECK (currency ~ '^[A-Z]{3}$'),
  opening_balance_minor bigint NOT NULL DEFAULT 0,
  color                 text CHECK (color IS NULL OR color ~ '^#[0-9a-fA-F]{6}$'),
  is_archived           boolean NOT NULL DEFAULT false,
  created_at            timestamptz NOT NULL DEFAULT now(),
  updated_at            timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT accounts_user_fk FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT accounts_currency_fk FOREIGN KEY (user_id, currency)
      REFERENCES users(id, base_currency),
  CONSTRAINT accounts_id_user_key UNIQUE (id, user_id)
);
CREATE UNIQUE INDEX accounts_user_name_key ON accounts (user_id, lower(name))
  WHERE NOT is_archived;

-- 5. categories ------------------------------------------------------------
CREATE TABLE categories (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id      uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name         text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 60),
  kind         category_kind NOT NULL,
  color        text CHECK (color IS NULL OR color ~ '^#[0-9a-fA-F]{6}$'),
  icon         text,
  is_system    boolean NOT NULL DEFAULT false,
  is_archived  boolean NOT NULL DEFAULT false,
  sort_order   smallint NOT NULL DEFAULT 0,
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT categories_id_user_key UNIQUE (id, user_id),
  CONSTRAINT categories_id_kind_key UNIQUE (id, kind)
);
CREATE UNIQUE INDEX categories_user_name_key ON categories (user_id, lower(name), kind)
  WHERE NOT is_archived;

-- 6. tags ------------------------------------------------------------------
CREATE TABLE tags (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name        text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 30),
  color       text CHECK (color IS NULL OR color ~ '^#[0-9a-fA-F]{6}$'),
  created_at  timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT tags_id_user_key UNIQUE (id, user_id)
);
CREATE UNIQUE INDEX tags_user_name_key ON tags (user_id, lower(name));

-- 7. import batches --------------------------------------------------------
CREATE TABLE import_batches (
  id                uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id           uuid NOT NULL,
  account_id        uuid NOT NULL,
  filename          text NOT NULL CHECK (char_length(filename) BETWEEN 1 AND 255),
  content_sha256    char(64) NOT NULL,
  status            import_status NOT NULL DEFAULT 'analyzed',
  detected_columns  text[],
  column_mapping    jsonb,
  row_count         integer NOT NULL DEFAULT 0 CHECK (row_count >= 0),
  imported_count    integer NOT NULL DEFAULT 0,
  duplicate_count   integer NOT NULL DEFAULT 0,
  error_count       integer NOT NULL DEFAULT 0,
  error_message     text,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  committed_at      timestamptz,
  undone_at         timestamptz,
  CONSTRAINT import_batches_user_fk FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT import_batches_account_fk FOREIGN KEY (account_id, user_id)
      REFERENCES accounts(id, user_id)
);
CREATE INDEX import_batches_user_created_idx ON import_batches (user_id, created_at DESC);

-- 8. transactions ----------------------------------------------------------
CREATE TABLE transactions (
  id                 uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id            uuid NOT NULL,
  account_id         uuid NOT NULL,
  category_id        uuid NOT NULL,
  kind               category_kind NOT NULL,
  amount_minor       bigint NOT NULL
                        CHECK (amount_minor > 0 AND amount_minor <= 1000000000000000),
  transaction_date   date NOT NULL,
  description        text NOT NULL CHECK (char_length(btrim(description)) BETWEEN 1 AND 200),
  notes              text CHECK (notes IS NULL OR char_length(notes) <= 2000),
  import_batch_id    uuid REFERENCES import_batches(id) ON DELETE SET NULL,
  import_fingerprint char(64) CHECK (import_fingerprint IS NULL
                        OR import_fingerprint ~ '^[0-9a-f]{64}$'),
  created_at         timestamptz NOT NULL DEFAULT now(),
  updated_at         timestamptz NOT NULL DEFAULT now(),
  deleted_at         timestamptz,
  CONSTRAINT transactions_user_fk FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT transactions_account_fk FOREIGN KEY (account_id, user_id)
      REFERENCES accounts(id, user_id),
  CONSTRAINT transactions_category_owner_fk FOREIGN KEY (category_id, user_id)
      REFERENCES categories(id, user_id),
  CONSTRAINT transactions_category_kind_fk FOREIGN KEY (category_id, kind)
      REFERENCES categories(id, kind),
  CONSTRAINT transactions_id_user_key UNIQUE (id, user_id)
);
CREATE INDEX transactions_user_date_idx
  ON transactions (user_id, transaction_date DESC, id DESC) WHERE deleted_at IS NULL;
CREATE INDEX transactions_user_category_date_idx
  ON transactions (user_id, category_id, transaction_date) WHERE deleted_at IS NULL;
CREATE INDEX transactions_user_account_date_idx
  ON transactions (user_id, account_id, transaction_date) WHERE deleted_at IS NULL;
CREATE UNIQUE INDEX transactions_fingerprint_key
  ON transactions (user_id, import_fingerprint) WHERE import_fingerprint IS NOT NULL;

-- 9. transaction tags ------------------------------------------------------
CREATE TABLE transaction_tags (
  transaction_id uuid NOT NULL,
  tag_id         uuid NOT NULL,
  user_id        uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  PRIMARY KEY (transaction_id, tag_id),
  CONSTRAINT transaction_tags_transaction_fk FOREIGN KEY (transaction_id, user_id)
      REFERENCES transactions(id, user_id) ON DELETE CASCADE,
  CONSTRAINT transaction_tags_tag_fk FOREIGN KEY (tag_id, user_id)
      REFERENCES tags(id, user_id) ON DELETE CASCADE
);
CREATE INDEX transaction_tags_tag_idx ON transaction_tags (tag_id);

-- 10. budgets --------------------------------------------------------------
CREATE TABLE budgets (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL,
  category_id   uuid NOT NULL,
  period_start  date NOT NULL CHECK (EXTRACT(DAY FROM period_start) = 1),
  limit_minor   bigint NOT NULL CHECK (limit_minor > 0),
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT budgets_user_fk FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT budgets_category_fk FOREIGN KEY (category_id, user_id)
      REFERENCES categories(id, user_id),
  CONSTRAINT budgets_user_category_period_key UNIQUE (user_id, category_id, period_start)
);

-- 11. savings goals --------------------------------------------------------
CREATE TABLE savings_goals (
  id            uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id       uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  name          text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 1 AND 80),
  target_minor  bigint NOT NULL CHECK (target_minor > 0),
  note          text CHECK (note IS NULL OR char_length(note) <= 500),
  deadline      date,
  status        goal_status NOT NULL DEFAULT 'active',
  created_at    timestamptz NOT NULL DEFAULT now(),
  updated_at    timestamptz NOT NULL DEFAULT now(),
  CONSTRAINT savings_goals_id_user_key UNIQUE (id, user_id)
);

CREATE TABLE goal_contributions (
  id             uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  goal_id        uuid NOT NULL,
  user_id        uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  amount_minor   bigint NOT NULL CHECK (amount_minor > 0),
  contributed_on date NOT NULL,
  note           text CHECK (note IS NULL OR char_length(note) <= 500),
  created_at     timestamptz NOT NULL DEFAULT now(),
  updated_at     timestamptz NOT NULL DEFAULT now(),
  deleted_at     timestamptz,
  CONSTRAINT goal_contributions_goal_fk FOREIGN KEY (goal_id, user_id)
      REFERENCES savings_goals(id, user_id) ON DELETE CASCADE
);
CREATE INDEX goal_contributions_goal_date_idx
  ON goal_contributions (goal_id, contributed_on DESC) WHERE deleted_at IS NULL;

-- 12. import rows ----------------------------------------------------------
CREATE TABLE import_rows (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  batch_id       uuid NOT NULL REFERENCES import_batches(id) ON DELETE CASCADE,
  row_number     integer NOT NULL CHECK (row_number > 0),
  raw            jsonb NOT NULL,
  normalized     jsonb,
  status         import_row_status NOT NULL,
  errors         jsonb NOT NULL DEFAULT '[]'::jsonb,
  transaction_id uuid REFERENCES transactions(id) ON DELETE SET NULL,
  CONSTRAINT import_rows_batch_row_key UNIQUE (batch_id, row_number)
);

-- 13. triggers -------------------------------------------------------------
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['users','accounts','categories','import_batches','transactions',
                           'budgets','savings_goals','goal_contributions']
  LOOP
    EXECUTE format(
      'CREATE TRIGGER %I_set_updated_at BEFORE UPDATE ON %I
       FOR EACH ROW EXECUTE FUNCTION set_updated_at()', t, t);
  END LOOP;
END $$;
```

**Why no `deleted_at` on accounts/categories/goals:** accounts and categories are referenced by historical rows and should stay resolvable; `is_archived` hides them from pickers without breaking joins. Goals expose `archived` status. Only user-facing undo (transactions, contributions) uses soft delete.

---

## 6. Invariants

| # | Invariant | Enforcement |
|---|---|---|
| I1 | Every row belongs to exactly one user; no cross-tenant references | `user_id` + composite FKs |
| I2 | `transactions.kind` always equals `categories.kind` | Composite FK `(category_id, kind)` |
| I3 | Account currency equals owner's base currency | Composite FK `(user_id, currency)` |
| I4 | Amounts are positive integers in minor units | `CHECK` |
| I5 | A transaction cannot reference a deleted account/category row | Plain FKs (archive never deletes) |
| I6 | One budget per category per month | Unique constraint |
| I7 | One refresh token hash globally | Unique index |
| I8 | One imported transaction per fingerprint per user | Partial unique index |
| I9 | Soft-deleted rows never affect aggregates | Repository convention + partial indexes + tests |
| I10 | A hard account delete is blocked while transactions or import batches reference it | FK `NO ACTION` (default) |

**Known trade-offs**

- Base-currency immutability (I3) means changing currency after data exists requires a migration; the API blocks it. This keeps every amount unambiguous.
- Account deletion is blocked by import history, not only transactions (superset of SRS FR-ACC-05). Users archive instead; deletion is a rare escape hatch.
- `ILIKE` search has no index at v1 volumes; if text search becomes hot, add `pg_trgm` + GIN as a measured optimization.
- No RLS: one application role, repository-level scoping, and composite FKs. Simpler migrations, easier local debugging, identical guarantees testable in integration.

---

## 7. Index strategy

| Index | Serves |
|---|---|
| `transactions_user_date_idx` (partial) | List, dashboard month KPIs, reports by range |
| `transactions_user_category_date_idx` | Category breakdown, budget spend, comparison |
| `transactions_user_account_date_idx` | Account balances, account filters |
| `transactions_fingerprint_key` | Import dedupe, re-import checks |
| `transaction_tags_tag_idx` | Tag filters, tag detail |
| `categories_user_name_key` | Duplicate-name validation |
| `budgets_user_category_period_key` | Upsert, month page |
| `goal_contributions_goal_date_idx` | Goal progress, contribution history |
| `refresh_tokens_hash_key` | Refresh lookup (point query) |
| `refresh_tokens_family_idx` | Reuse detection + family revocation |

Verified with `EXPLAIN (ANALYZE, BUFFERS)` for: filtered transaction list with totals, dashboard category breakdown, budget progress. Expected plans are index scans on the partial date indexes with a sort on `(transaction_date DESC, id DESC)`.

---

## 8. Query patterns

### 8.1 Account balances

```sql
SELECT a.id, a.name, a.type, a.currency, a.is_archived,
       a.opening_balance_minor
       + COALESCE(SUM(CASE WHEN t.kind = 'income'
                           THEN t.amount_minor
                           ELSE -t.amount_minor END), 0) AS balance_minor
FROM accounts a
LEFT JOIN transactions t
       ON t.account_id = a.id
      AND t.user_id   = a.user_id
      AND t.deleted_at IS NULL
WHERE a.user_id = :user_id
  AND (:include_archived OR NOT a.is_archived)
GROUP BY a.id
ORDER BY a.is_archived, a.name;
```

Liability display rule: for `credit_card`, the API returns the same signed value; the UI renders `balance_minor < 0` as *Owed*. A credit card with a negative opening balance and expenses becomes progressively more negative.

### 8.2 Transaction list with filtered totals

Two queries in one transaction (or one CTE returning both) keep pagination and totals consistent:

```sql
-- page
SELECT t.id, t.transaction_date, t.kind, t.amount_minor, t.description, t.notes,
       t.account_id, a.name AS account_name,
       t.category_id, c.name AS category_name, c.color AS category_color,
       COALESCE(array_agg(tg.name ORDER BY tg.name) FILTER (WHERE tg.id IS NOT NULL), '{}') AS tags
FROM transactions t
JOIN accounts   a ON a.id = t.account_id
JOIN categories c ON c.id = t.category_id
LEFT JOIN transaction_tags tt ON tt.transaction_id = t.id
LEFT JOIN tags tg ON tg.id = tt.tag_id
WHERE t.user_id = :user_id
  AND t.deleted_at IS NULL
  AND t.transaction_date >= :from AND t.transaction_date < :to
  AND (COALESCE(:account_ids, '{}') = '{}' OR t.account_id = ANY(:account_ids))
  AND (COALESCE(:category_ids,'{}') = '{}' OR t.category_id = ANY(:category_ids))
  AND (:kind IS NULL OR t.kind = :kind)
  AND (:q IS NULL OR t.description ILIKE '%' || :q || '%' OR t.notes ILIKE '%' || :q || '%')
  AND (:min_amount IS NULL OR t.amount_minor >= :min_amount)
  AND (:max_amount IS NULL OR t.amount_minor <= :max_amount)
GROUP BY t.id, a.name, c.name, c.color
ORDER BY t.transaction_date DESC, t.id DESC
LIMIT :limit OFFSET :offset;

-- totals over the whole filtered set
SELECT COUNT(*) AS transaction_count,
       COALESCE(SUM(t.amount_minor) FILTER (WHERE t.kind = 'income'), 0)  AS income_minor,
       COALESCE(SUM(t.amount_minor) FILTER (WHERE t.kind = 'expense'), 0) AS expense_minor
FROM transactions t
WHERE t.user_id = :user_id
  AND t.deleted_at IS NULL
  AND /* same predicates as above */ TRUE;
```

Tag filtering uses `EXISTS (SELECT 1 FROM transaction_tags tt WHERE tt.transaction_id = t.id AND tt.tag_id = ANY(:tag_ids))` to avoid multiplying rows; the page query above aggregates tags only after filtering.

### 8.3 Dashboard KPIs and deltas

```sql
SELECT date_trunc('month', t.transaction_date)::date AS month,
       SUM(t.amount_minor) FILTER (WHERE t.kind = 'income')  AS income_minor,
       SUM(t.amount_minor) FILTER (WHERE t.kind = 'expense') AS expense_minor
FROM transactions t
WHERE t.user_id = :user_id
  AND t.deleted_at IS NULL
  AND t.transaction_date >= :current_month_start
  AND t.transaction_date <  :next_month_start
GROUP BY 1;
```

Run for the current and previous month (one query with an `IN` over two month starts), then compute net, savings rate, and deltas in the service. Deltas are `null` when the baseline is zero — never `Infinity` or `NaN`.

### 8.4 Cash-flow series (12 months, zero-filled)

```sql
WITH months AS (
  SELECT generate_series(:first_month, :last_month, interval '1 month')::date AS month
), agg AS (
  SELECT date_trunc('month', t.transaction_date)::date AS month,
         SUM(t.amount_minor) FILTER (WHERE t.kind = 'income')  AS income_minor,
         SUM(t.amount_minor) FILTER (WHERE t.kind = 'expense') AS expense_minor
  FROM transactions t
  WHERE t.user_id = :user_id
    AND t.deleted_at IS NULL
    AND t.transaction_date >= :first_month
    AND t.transaction_date <  :end_exclusive
  GROUP BY 1
)
SELECT m.month,
       COALESCE(agg.income_minor, 0)  AS income_minor,
       COALESCE(agg.expense_minor, 0) AS expense_minor,
       COALESCE(agg.income_minor, 0) - COALESCE(agg.expense_minor, 0) AS net_minor
FROM months m
LEFT JOIN agg USING (month)
ORDER BY m.month;
```

### 8.5 Category breakdown

```sql
SELECT t.category_id, c.name, c.color, c.is_archived,
       SUM(t.amount_minor) AS spent_minor,
       COUNT(*)            AS transaction_count,
       AVG(t.amount_minor)::bigint AS average_minor
FROM transactions t
JOIN categories c ON c.id = t.category_id
WHERE t.user_id = :user_id
  AND t.kind = 'expense'
  AND t.deleted_at IS NULL
  AND t.transaction_date >= :from AND t.transaction_date < :to
GROUP BY t.category_id, c.name, c.color, c.is_archived
ORDER BY spent_minor DESC;
```

Shares are computed in the service from the total expense for the same filtered range, so they always sum to 100 % (within display rounding).

### 8.6 Budget progress

```sql
SELECT b.id, b.category_id, c.name, c.color, c.is_archived,
       b.limit_minor,
       COALESCE(SUM(t.amount_minor), 0) AS spent_minor
FROM budgets b
JOIN categories c ON c.id = b.category_id
LEFT JOIN transactions t
       ON t.user_id    = b.user_id
      AND t.category_id = b.category_id
      AND t.deleted_at IS NULL
      AND t.kind = 'expense'
      AND t.transaction_date >= b.period_start
      AND t.transaction_date <  (b.period_start + interval '1 month')::date
WHERE b.user_id = :user_id
  AND b.period_start = :month_start
GROUP BY b.id, c.name, c.color, c.is_archived
ORDER BY c.name;
```

Month arithmetic uses `period_start + interval '1 month'`, which is safe for the first of a month. Boundaries were already resolved in the user's timezone before the query.

### 8.7 Goal progress

```sql
SELECT g.id, g.name, g.target_minor, g.deadline, g.status,
       COALESCE(SUM(c.amount_minor), 0) AS contributed_minor,
       COUNT(c.id)                     AS contribution_count
FROM savings_goals g
LEFT JOIN goal_contributions c
       ON c.goal_id = g.id
      AND c.deleted_at IS NULL
WHERE g.user_id = :user_id
  AND (:include_archived OR g.status <> 'archived')
GROUP BY g.id
ORDER BY g.created_at DESC;
```

### 8.8 Import fingerprint

Computed in Python before insert:

```text
sha256( account_id ‖ '|' ‖ transaction_date.isoformat() ‖ '|' ‖ str(amount_minor) ‖ '|' ‖ normalize(description) )
```

`normalize` lowercases, collapses whitespace, and removes leading processor markers (`*`, `#`) and surrounding quotes; trailing card/merchant digits are kept because they distinguish merchants. Stored as lowercase hex. The partial unique index turns a race between two concurrent imports into a `23505` handled as a duplicate, not a 500.

---

## 9. Seed data

### 9.1 Default categories (created per user at registration, `is_system = true`)

| Kind | Categories |
|---|---|
| Expense | Housing, Groceries, Dining, Transport, Utilities, Health, Entertainment, Shopping, Subscriptions, Travel, Education, Other |
| Income | Salary, Freelance, Investments, Other Income |

Seed insertion and user creation share one transaction; a failed seed rolls back registration.

### 9.2 Demo workspace (idempotent seed script)

- User: `demo@ledgerly.app` / `DemoPass123!`, currency `USD`, timezone `America/New_York`.
- Accounts: Everyday Checking (checking, opening 4 200.00), High-Yield Savings (savings, opening 12 500.00), Wallet (cash, 180.00), Travel Card (credit_card, −640.00).
- 14 months of transactions (~600 rows), deterministic RNG seed, realistic payees, weekday-weighted dates, 8 % of rows tagged (`vacation`, `reimbursable`, `work`), 1.5 % soft-deleted to exercise undo.
- Budgets for the current and previous month across 6 expense categories.
- Goals: Japan trip (target 4 500, deadline +8 months, 3 contributions), Emergency fund (target 10 000, 5 contributions), New laptop (target reached, derived as achieved).
- One committed import batch with 42 imported and 3 duplicate rows, plus its `import_rows` audit trail.
- Guard: if the demo user exists, the script exits without changes (unless `--reset` is passed, which deletes only that user and reseeds).

---

## 10. Migrations and operational notes

- **Alembic** with `compare_type=True`, `compare_server_default=True`; naming conventions configured so constraint names are stable and autogenerate diffs stay readable.
- One initial migration for the schema above; later changes are additive. Enum additions use `ALTER TYPE ... ADD VALUE` in their own migration (transaction-safe considerations documented).
- Migrations run at container start via an entrypoint script (`alembic upgrade head`) before Uvicorn boots; the API container waits for a healthy database.
- `alembic downgrade -1` must work locally for every revision; CI runs upgrade → downgrade → upgrade against a scratch database.
- Connection pool: SQLAlchemy async with `pool_size=10`, `max_overflow=10`, `pool_pre_ping=True`.
- Session settings: `statement_timeout` (5 s for API requests), `idle_in_transaction_session_timeout` (10 s) to prevent stuck transactions.
- All timestamps are written by the database (`now()`), never by the client.
- A `demo-reset` task truncates only the demo user's data (`DELETE FROM users WHERE email = ...` cascades) and re-runs the seed.
- Backups are out of scope for the demo, but the volume `pgdata` is named and the README documents `pg_dump` for local snapshots.

---

## 11. Data-volume assumptions

| Table | Demo | Design target |
|---|---|---|
| users | 1 | 10³ |
| transactions | ~600 | 10⁴ per user |
| categories | 16 per user | 60 |
| budgets | ~18 | 240 per user/year |
| goals / contributions | 3 / 10 | 20 / 500 |
| import rows | 45 | 20 000 per batch |

The schema and indexes target this range comfortably; beyond it, the next step is partitioning transactions by month and materializing monthly aggregates — explicitly post-v1.

---

*End of database design. HTTP contract: `03-api-architecture.md`. Delivery sequencing: `04-roadmap.md`.*
