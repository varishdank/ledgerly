from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Category, Transaction
from app.models.enums import AccountType, CategoryKind


async def _make_user(session: AsyncSession, email: str) -> Any:
    from app.core.security import hash_password
    from app.models import User
    from app.repositories.categories import CategoryRepository

    user = User(
        email=email,
        password_hash=hash_password("CorrectHorse9"),
        display_name="Constraint Tester",
        base_currency="USD",
    )
    session.add(user)
    await session.flush()
    await CategoryRepository(session).seed_defaults(user.id)
    await session.flush()
    return user


async def test_composite_foreign_key_blocks_cross_user_transactions(
    session: AsyncSession,
) -> None:
    alice = await _make_user(session, "alice@example.com")
    bob = await _make_user(session, "bob@example.com")
    await session.commit()

    bob_account = Account(
        user_id=bob.id,
        name="Bob checking",
        type=AccountType.CHECKING,
        currency="USD",
    )
    session.add(bob_account)
    await session.flush()

    alice_category = await session.scalar(
        select(Category).where(Category.user_id == alice.id, Category.kind == CategoryKind.EXPENSE)
    )
    assert alice_category is not None

    session.add(
        Transaction(
            user_id=alice.id,
            account_id=bob_account.id,
            category_id=alice_category.id,
            kind=CategoryKind.EXPENSE,
            amount_minor=1_000,
            transaction_date=date.today(),
            description="Cross-tenant attack",
        )
    )

    with pytest.raises(IntegrityError):
        await session.flush()


async def test_transaction_kind_must_match_its_category(session: AsyncSession) -> None:
    user = await _make_user(session, "carol@example.com")
    account = Account(
        user_id=user.id,
        name="Carol checking",
        type=AccountType.CHECKING,
        currency="USD",
    )
    session.add(account)
    await session.flush()

    income_category = await session.scalar(
        select(Category).where(Category.user_id == user.id, Category.kind == CategoryKind.INCOME)
    )
    assert income_category is not None

    session.add(
        Transaction(
            user_id=user.id,
            account_id=account.id,
            category_id=income_category.id,
            kind=CategoryKind.EXPENSE,
            amount_minor=1_000,
            transaction_date=date.today(),
            description="Mismatched kind",
        )
    )

    with pytest.raises(IntegrityError):
        await session.flush()


async def test_money_must_be_positive(session: AsyncSession) -> None:
    user = await _make_user(session, "dave@example.com")
    account = Account(
        user_id=user.id,
        name="Dave checking",
        type=AccountType.CHECKING,
        currency="USD",
    )
    session.add(account)
    await session.flush()

    category = await session.scalar(
        select(Category).where(Category.user_id == user.id, Category.kind == CategoryKind.EXPENSE)
    )
    assert category is not None

    session.add(
        Transaction(
            user_id=user.id,
            account_id=account.id,
            category_id=category.id,
            kind=CategoryKind.EXPENSE,
            amount_minor=0,
            transaction_date=date.today(),
            description="Zero amount",
        )
    )

    with pytest.raises(IntegrityError):
        await session.flush()


async def test_duplicate_import_fingerprints_are_rejected(
    session: AsyncSession,
) -> None:
    user = await _make_user(session, "erin@example.com")
    account = Account(
        user_id=user.id,
        name="Erin checking",
        type=AccountType.CHECKING,
        currency="USD",
    )
    session.add(account)
    await session.flush()

    category = await session.scalar(
        select(Category).where(Category.user_id == user.id, Category.kind == CategoryKind.EXPENSE)
    )
    assert category is not None

    fingerprint = "a" * 64
    for description in ("First", "Second"):
        session.add(
            Transaction(
                user_id=user.id,
                account_id=account.id,
                category_id=category.id,
                kind=CategoryKind.EXPENSE,
                amount_minor=1_000,
                transaction_date=date.today(),
                description=description,
                import_fingerprint=fingerprint,
            )
        )

    with pytest.raises(IntegrityError):
        await session.flush()


async def test_users_email_is_stored_lowercase(session: AsyncSession) -> None:
    from app.core.security import hash_password
    from app.models import User

    session.add(
        User(
            email="MixedCase@Example.com",
            password_hash=hash_password("CorrectHorse9"),
            display_name="Case Test",
            base_currency="USD",
        )
    )

    with pytest.raises(IntegrityError):
        await session.flush()
