# ADR 0001 — `transactions.kind` reuses the `category_kind` enum

- **Status:** accepted
- **Date:** 2026-12-14
- **Supersedes:** the separate `transaction_kind` type in `docs/specs/02-database-design.md`

## Context

The database design denormalizes a transaction's `kind` (`income` / `expense`) so list
and aggregate queries can filter without joining `categories`. Integrity is enforced
with a composite foreign key:

```sql
FOREIGN KEY (category_id, kind) REFERENCES categories (id, kind)
```

The design also declared a second PostgreSQL enum, `transaction_kind`, with the same
values as `category_kind`. PostgreSQL requires the referencing and referenced columns
of a composite foreign key to have *identical* types, so the initial migration failed
with:

```
foreign key constraint "transactions_category_kind_fk" cannot be implemented
DETAIL: Key columns "kind" and "kind" are of incompatible types:
        transaction_kind and category_kind.
```

## Decision

`transactions.kind` is typed `category_kind` — the same type as `categories.kind`.
The Python `TransactionKind` name remains as an alias of `CategoryKind` for readability
at call sites.

## Consequences

- The composite foreign key works as designed: a transaction cannot point at a category
  whose kind differs.
- Writing a transaction must still derive `kind` from the category; the FK enforces it
  rather than a trigger or application convention.
- Schema drift checks (`alembic check`) confirm models and migrations agree.
- The `transaction_kind` enum no longer exists; the SRS/API docs only speak of
  `income`/`expense` values, so no API contract changes.
