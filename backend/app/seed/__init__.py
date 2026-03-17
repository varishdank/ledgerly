from __future__ import annotations

import calendar
import hashlib
from datetime import UTC, date, datetime, timedelta

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.csv import fingerprint_for
from app.core.security import hash_password
from app.core.time import add_months
from app.db.session import SessionFactory
from app.models import Account, Budget, Category, GoalContribution, SavingsGoal, Transaction, User
from app.models.enums import (
    AccountType,
    GoalCadence,
    GoalStatus,
    ImportRowStatus,
    ImportStatus,
    TransactionKind,
)
from app.models.imports import ImportBatch, ImportRow
from app.repositories.categories import DEFAULT_CATEGORIES, CategoryRepository

log = structlog.get_logger("ledgerly.seed")

DEMO_ACCOUNTS = (
    ("Everyday Checking", AccountType.CHECKING, 420_000),
    ("High-Yield Savings", AccountType.SAVINGS, 1_250_000),
    ("Wallet", AccountType.CASH, 18_000),
    ("Travel Card", AccountType.CREDIT_CARD, -64_000),
)

# Current-month rows keep recognizable descriptions for screenshots and the
# reviewer walkthrough; Dining deliberately exceeds its $500 budget.
CURRENT_MONTH_TRANSACTIONS = (
    ("Groceries", 8_421, "FreshMart Market", 7),
    ("Dining", 2_450, "Coffee House", 6),
    ("Transport", 3_200, "Metro reload", 5),
    ("Shopping", 5_900, "Clothing Store", 4),
    ("Groceries", 6_110, "Corner Grocery", 3),
    ("Dining", 4_780, "Bistro Kitchen", 2),
    ("Groceries", 7_640, "Supermarket", 1),
    ("Dining", 51_200, "Bistro Kitchen — group dinner", 1),
    ("Transport", 1_850, "Ride Share", 0),
)

CURRENT_MONTH_INCOME = (
    ("Salary", 620_000, "Acme Corp payroll", 6),
    ("Freelance", 85_000, "Design retainer", 2),
)

# Deterministic monthly history (14 months) for the dashboard cash-flow chart
# and analytics comparisons. Amounts vary slightly month to month.
HISTORY_MONTHS = 14
HISTORY_EXPENSES = (
    # (category, base minor, variance minor, day)
    ("Housing", 185_000, 0, 1),
    ("Utilities", 14_200, 1_800, 12),
    ("Groceries", 21_000, 3_500, 8),
    ("Groceries", 6_400, 1_200, 21),
    ("Dining", 7_300, 2_400, 15),
    ("Transport", 5_050, 900, 6),
    ("Subscriptions", 4_899, 0, 3),
)


async def seed_demo_if_needed(settings: Settings) -> None:
    async with SessionFactory() as session:
        existing = await session.scalar(select(User.id).where(User.email == settings.demo_email))
        if existing is not None:
            return
        await _seed(session, settings)
        await session.commit()
        log.info("demo_seeded", email=settings.demo_email)


async def _seed(session: AsyncSession, settings: Settings) -> None:
    user = User(
        email=settings.demo_email.lower(),
        password_hash=hash_password(settings.demo_password),
        display_name="Maya Chen",
        base_currency="GBP",
        timezone="Europe/London",
        last_login_at=datetime.now(UTC),
    )
    session.add(user)
    await session.flush()

    await CategoryRepository(session).seed_defaults(user.id)

    accounts = [
        Account(
            user_id=user.id,
            name=name,
            type=account_type,
            currency="GBP",
            opening_balance_minor=opening,
            color=color,
        )
        for (name, account_type, opening), color in zip(
            DEMO_ACCOUNTS, ("#4F46E5", "#0E9384", "#D97706", "#BE123C"), strict=True
        )
    ]
    session.add_all(accounts)
    await session.flush()

    categories_result = await session.execute(select(Category).where(Category.user_id == user.id))
    categories = {category.name: category for category in categories_result.scalars()}

    today = date.today()
    checking = accounts[0]

    transaction_rows: list[Transaction] = []
    for index, (category_name, amount, description, days_ago) in enumerate(
        CURRENT_MONTH_TRANSACTIONS
    ):
        category = categories[category_name]
        account = accounts[1 + index % 2] if index % 5 == 0 else checking
        transaction_rows.append(
            Transaction(
                user_id=user.id,
                account_id=account.id,
                category_id=category.id,
                kind=TransactionKind.EXPENSE,
                amount_minor=amount,
                transaction_date=today - timedelta(days=days_ago),
                description=description,
            )
        )

    for category_name, amount, description, days_ago in CURRENT_MONTH_INCOME:
        category = categories[category_name]
        transaction_rows.append(
            Transaction(
                user_id=user.id,
                account_id=checking.id,
                category_id=category.id,
                kind=TransactionKind.INCOME,
                amount_minor=amount,
                transaction_date=today - timedelta(days=days_ago),
                description=description,
            )
        )
    session.add_all(transaction_rows)
    await session.flush()

    _seed_history(session, user, accounts, categories, today)
    await _seed_import_batch(session, user, checking, categories, today)

    period_start = today.replace(day=1)
    for category_name, limit in (("Groceries", 90_000), ("Dining", 50_000), ("Transport", 30_000)):
        session.add(
            Budget(
                user_id=user.id,
                category_id=categories[category_name].id,
                period_start=period_start,
                limit_minor=limit,
            )
        )

    japan = SavingsGoal(
        user_id=user.id,
        name="Japan trip",
        target_minor=450_000,
        note="Flights and ten days",
        deadline=today + timedelta(days=240),
        cadence=GoalCadence.MONTHLY,
        status=GoalStatus.ACTIVE,
    )
    emergency = SavingsGoal(
        user_id=user.id,
        name="Emergency fund",
        target_minor=1_000_000,
        deadline=today + timedelta(days=365),
        cadence=GoalCadence.MONTHLY,
        status=GoalStatus.ACTIVE,
    )
    session.add_all([japan, emergency])
    await session.flush()

    session.add_all(
        [
            GoalContribution(
                goal_id=japan.id,
                user_id=user.id,
                amount_minor=50_000,
                contributed_on=today - timedelta(days=40),
                note="First transfer",
            ),
            GoalContribution(
                goal_id=japan.id,
                user_id=user.id,
                amount_minor=78_000,
                contributed_on=today - timedelta(days=10),
            ),
            GoalContribution(
                goal_id=emergency.id,
                user_id=user.id,
                amount_minor=200_000,
                contributed_on=today - timedelta(days=25),
            ),
        ]
    )


def _clamp_day(month_start: date, day: int) -> date:
    last = calendar.monthrange(month_start.year, month_start.month)[1]
    return month_start.replace(day=min(day, last))


def _seed_history(
    session: AsyncSession,
    user: User,
    accounts: list[Account],
    categories: dict[str, Category],
    today: date,
) -> None:
    checking = accounts[0]
    descriptions = {
        "Housing": "Maple Street rent",
        "Utilities": "Utility bill",
        "Groceries": "Weekly shop",
        "Dining": "Dinner out",
        "Transport": "Transit pass",
        "Subscriptions": "Streaming bundle",
    }
    rows: list[Transaction] = []
    for offset in range(1, HISTORY_MONTHS):
        month = add_months(today.replace(day=1), -offset)
        rows.append(
            Transaction(
                user_id=user.id,
                account_id=checking.id,
                category_id=categories["Salary"].id,
                kind=TransactionKind.INCOME,
                amount_minor=620_000,
                transaction_date=_clamp_day(month, 5),
                description="Acme Corp payroll",
            )
        )
        if offset % 3 != 0:
            rows.append(
                Transaction(
                    user_id=user.id,
                    account_id=checking.id,
                    category_id=categories["Freelance"].id,
                    kind=TransactionKind.INCOME,
                    amount_minor=85_000,
                    transaction_date=_clamp_day(month, 18),
                    description="Design retainer",
                )
            )
        for index, (category_name, base, variance, day) in enumerate(HISTORY_EXPENSES):
            amount = base
            if variance:
                wobble = ((offset * 37 + index * 101) % (2 * variance + 1)) - variance
                amount = base + wobble
            rows.append(
                Transaction(
                    user_id=user.id,
                    account_id=checking.id,
                    category_id=categories[category_name].id,
                    kind=TransactionKind.EXPENSE,
                    amount_minor=amount,
                    transaction_date=_clamp_day(month, day),
                    description=descriptions[category_name],
                )
            )
    session.add_all(rows)


async def _seed_import_batch(
    session: AsyncSession,
    user: User,
    checking: Account,
    categories: dict[str, Category],
    today: date,
) -> None:
    previous_month = add_months(today.replace(day=1), -1)
    samples = (
        ("FUEL STATION 442", 4_520, "Transport", 20),
        ("GROCERY STORE #123", 6_110, "Groceries", 14),
        ("ONLINE MARKETPLACE", 3_399, "Shopping", 9),
    )
    content = "Date,Description,Amount\n" + "\n".join(
        f"{_clamp_day(previous_month, day).isoformat()},{desc},-{amount / 100:.2f}"
        for desc, amount, _cat, day in samples
    )
    committed_at = datetime(
        previous_month.year,
        previous_month.month,
        calendar.monthrange(previous_month.year, previous_month.month)[1],
        12,
        0,
        tzinfo=UTC,
    )
    batch = ImportBatch(
        user_id=user.id,
        account_id=checking.id,
        filename="sample-bank.csv",
        content_sha256=hashlib.sha256(content.encode()).hexdigest(),
        status=ImportStatus.COMMITTED,
        detected_columns=["Date", "Description", "Amount"],
        detected_encoding="utf-8",
        detected_delimiter=",",
        has_header=True,
        column_mapping={
            "date": "Date",
            "description": "Description",
            "amount": "Amount",
            "debit": None,
            "credit": None,
            "category": None,
            "date_format": "YYYY-MM-DD",
            "decimal_separator": ".",
            "sign_convention": "signed",
            "default_category_id": None,
        },
        row_count=len(samples),
        imported_count=len(samples),
        duplicate_count=0,
        error_count=0,
        created_at=committed_at,
        committed_at=committed_at,
    )
    session.add(batch)
    await session.flush()

    import_rows: list[ImportRow] = []
    for number, (description, amount, category_name, day) in enumerate(samples, start=1):
        tx_date = _clamp_day(previous_month, day)
        fingerprint = fingerprint_for(checking.id, tx_date, amount, description)
        transaction = Transaction(
            user_id=user.id,
            account_id=checking.id,
            category_id=categories[category_name].id,
            kind=TransactionKind.EXPENSE,
            amount_minor=amount,
            transaction_date=tx_date,
            description=description,
            import_batch_id=batch.id,
            import_fingerprint=fingerprint,
        )
        session.add(transaction)
        await session.flush()
        import_rows.append(
            ImportRow(
                batch_id=batch.id,
                row_number=number,
                raw={
                    "Date": tx_date.isoformat(),
                    "Description": description,
                    "Amount": f"-{amount / 100:.2f}",
                },
                normalized={
                    "date": tx_date.isoformat(),
                    "description": description,
                    "amount_minor": amount,
                    "kind": "expense",
                    "category_id": str(categories[category_name].id),
                    "category_name": category_name,
                    "fingerprint": fingerprint,
                },
                status=ImportRowStatus.IMPORTED,
                errors=[],
                transaction_id=transaction.id,
            )
        )
    session.add_all(import_rows)


__all__ = ["DEFAULT_CATEGORIES", "seed_demo_if_needed"]
