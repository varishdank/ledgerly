from __future__ import annotations

import calendar
import hashlib
import math
import random
from datetime import UTC, date, datetime, timedelta

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.csv import fingerprint_for
from app.core.security import hash_password
from app.core.time import add_months
from app.db.session import SessionFactory
from app.models import (
    Account,
    Budget,
    Category,
    GoalContribution,
    SavedView,
    SavingsGoal,
    Transaction,
    User,
)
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
    ("Wallet", AccountType.CASH, 180_000),
    ("Travel Card", AccountType.CREDIT_CARD, -64_000),
)

# The demo workspace is generated, not hardcoded: a seeded PRNG produces a
# plausible year of transactions (plus the current partial month) ending
# today, so reseeding on any date yields fresh, realistic sample data.
# Fixed seed on purpose: reseeding on the same day reproduces the same
# numbers, which keeps screenshots and walkthroughs stable. The dates
# still move with "today", so a reseed next month looks fresh.
GENERATOR_SEED = 20261214
HISTORY_MONTHS = 12

MERCHANTS: dict[str, tuple[str, ...]] = {
    "Housing": ("Rent Payment",),
    "Utilities": ("Utility Bill", "Electric Utility", "Internet Provider"),
    "Groceries": (
        "FreshMart Market",
        "Corner Grocery",
        "Supermarket",
        "City Grocery",
        "Farmers Market",
    ),
    "Dining": ("Coffee House", "Bistro Kitchen", "Noodle Bar", "Pizza Place", "Bakery Cafe"),
    "Transport": ("Metro Reload", "Ride Share", "City Transit", "Parking"),
    "Health": ("Pharmacy", "Dentist", "Clinic"),
    "Entertainment": ("Cinema", "Theater Tickets", "Museum Tickets"),
    "Shopping": ("Clothing Store", "Online Marketplace", "Electronics Store", "Home Goods"),
    "Subscriptions": ("Streaming Service", "Music Subscription", "Cloud Storage"),
    "Travel": ("Hotel Booking", "Flight Booking", "Train Tickets"),
    "Education": ("Online Course", "Bookshop", "Tutoring"),
    "Salary": ("Employer Payroll",),
    "Freelance": ("Client Payment", "Freelance Work"),
}

# Per-transaction amount ranges in minor units, per expense category.
AMOUNT_RANGES: dict[str, tuple[int, int]] = {
    "Utilities": (4_500, 16_000),
    "Groceries": (1_800, 11_500),
    "Dining": (900, 8_500),
    "Transport": (1_200, 6_500),
    "Health": (1_500, 9_000),
    "Entertainment": (1_200, 7_000),
    "Shopping": (1_900, 14_000),
    "Subscriptions": (399, 4_999),
    "Travel": (9_000, 60_000),
    "Education": (1_500, 12_000),
}

# Transactions per month per category (min, max).
MONTHLY_COUNTS: dict[str, tuple[int, int]] = {
    "Utilities": (1, 2),
    "Groceries": (3, 5),
    "Dining": (2, 4),
    "Transport": (2, 3),
    "Health": (0, 1),
    "Entertainment": (0, 1),
    "Shopping": (0, 2),
    "Subscriptions": (1, 2),
    "Travel": (0, 1),
    "Education": (0, 1),
}

GOAL_SPECS: tuple[tuple[str, int, str], ...] = (
    ("Holiday trip", 450_000, "Flights and hotels"),
    ("Emergency fund", 1_000_000, "Three to six months of expenses"),
)

CONTRIBUTION_NOTES = ("Monthly transfer", "Payday saving", "Transfer")


async def seed_demo_if_needed(settings: Settings) -> None:
    async with SessionFactory() as session:
        existing = await session.scalar(select(User.id).where(User.email == settings.demo_email))
        if existing is not None:
            return
        await _seed(session, settings)
        await session.commit()
        log.info("demo_seeded", email=settings.demo_email)


async def _seed(session: AsyncSession, settings: Settings) -> None:
    rng = random.Random(GENERATOR_SEED)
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
    rows, current_spend = _generate_transactions(rng, user, accounts, categories, today)
    session.add_all(rows)
    await session.flush()

    await _seed_import_batch(rng, session, user, accounts[0], categories, today)
    _seed_budgets(session, user, categories, today, current_spend)
    await _seed_goals(rng, session, user, today)
    _seed_presets(session, user)


def _generate_transactions(
    rng: random.Random,
    user: User,
    accounts: list[Account],
    categories: dict[str, Category],
    today: date,
) -> tuple[list[Transaction], dict[str, int]]:
    checking, savings, wallet = accounts[0], accounts[1], accounts[2]
    rows: list[Transaction] = []
    current_spend: dict[str, int] = {}

    def add(
        category_name: str,
        kind: TransactionKind,
        amount: int,
        tx_date: date,
        account: Account,
    ) -> None:
        rows.append(
            Transaction(
                user_id=user.id,
                account_id=account.id,
                category_id=categories[category_name].id,
                kind=kind,
                amount_minor=amount,
                transaction_date=tx_date,
                description=rng.choice(MERCHANTS[category_name]),
            )
        )

    for offset in range(HISTORY_MONTHS - 1, -1, -1):
        month = add_months(today.replace(day=1), -offset)
        is_current = offset == 0
        last_day = calendar.monthrange(month.year, month.month)[1]
        max_day = today.day if is_current else last_day

        def random_day(low: int = 1, _month: date = month, _max_day: int = max_day) -> date:
            return _month.replace(day=rng.randint(low, _max_day))

        # Income: salary early in the month, freelance most months.
        add(
            "Salary",
            TransactionKind.INCOME,
            rng.randint(580_000, 650_000),
            random_day(1) if max_day < 5 else month.replace(day=rng.randint(1, 5)),
            checking,
        )
        if rng.random() < 0.65 and max_day >= 10:
            low = 10
            add(
                "Freelance",
                TransactionKind.INCOME,
                rng.randint(40_000, 120_000),
                month.replace(day=rng.randint(low, max_day)),
                checking,
            )

        # Rent on the first, when the month has begun.
        add(
            "Housing",
            TransactionKind.EXPENSE,
            rng.randint(175_000, 195_000),
            month.replace(day=1),
            checking,
        )
        if is_current:
            current_spend["Housing"] = rows[-1].amount_minor

        for category_name, (low_count, high_count) in MONTHLY_COUNTS.items():
            for _ in range(rng.randint(low_count, high_count)):
                lo, hi = AMOUNT_RANGES[category_name]
                amount = rng.randint(lo, hi)
                roll = rng.random()
                if category_name in ("Dining", "Groceries", "Transport") and roll < 0.15:
                    account = wallet
                elif roll < 0.2:
                    account = savings
                else:
                    account = checking
                add(category_name, TransactionKind.EXPENSE, amount, random_day(), account)
                if is_current:
                    current_spend[category_name] = current_spend.get(category_name, 0) + amount

    return rows, current_spend


def _seed_budgets(
    session: AsyncSession,
    user: User,
    categories: dict[str, Category],
    today: date,
    current_spend: dict[str, int],
) -> None:
    """Budgets derived from generated spend: Dining deliberately over its limit."""
    limits: dict[str, int] = {}
    dining = current_spend.get("Dining", 0)
    if dining > 0:
        limit = (dining // 10_000) * 10_000
        if limit >= dining:
            limit -= 10_000
        limits["Dining"] = max(10_000, limit)
    groceries = current_spend.get("Groceries", 0)
    if groceries > 0:
        limits["Groceries"] = max(10_000, math.ceil(groceries * 1.4 / 10_000) * 10_000)
    transport = current_spend.get("Transport", 0)
    if transport > 0:
        limits["Transport"] = max(10_000, math.ceil(transport * 1.5 / 10_000) * 10_000)

    period_start = today.replace(day=1)
    for category_name, limit in limits.items():
        session.add(
            Budget(
                user_id=user.id,
                category_id=categories[category_name].id,
                period_start=period_start,
                limit_minor=limit,
            )
        )


async def _seed_goals(rng: random.Random, session: AsyncSession, user: User, today: date) -> None:
    goals: list[SavingsGoal] = []
    for name, target, note in GOAL_SPECS:
        goal = SavingsGoal(
            user_id=user.id,
            name=name,
            target_minor=target,
            note=note,
            deadline=today + timedelta(days=rng.randint(180, 420)),
            cadence=GoalCadence.MONTHLY,
            status=GoalStatus.ACTIVE,
        )
        session.add(goal)
        goals.append(goal)
    await session.flush()

    contributions: list[GoalContribution] = []
    for goal in goals:
        total = 0
        for _ in range(rng.randint(1, 3)):
            amount = rng.randint(20_000, 80_000)
            if total + amount >= goal.target_minor:
                break
            total += amount
            contributions.append(
                GoalContribution(
                    goal_id=goal.id,
                    user_id=user.id,
                    amount_minor=amount,
                    contributed_on=today - timedelta(days=rng.randint(5, 60)),
                    note=rng.choice(CONTRIBUTION_NOTES),
                )
            )
    session.add_all(contributions)


def _seed_presets(session: AsyncSession, user: User) -> None:
    presets = (
        ("Last 6 months", {"preset": "last-6"}),
        ("Recent expenses", {"preset": "last-3", "kind": "expense"}),
        ("Income this month", {"preset": "this-month", "kind": "income"}),
    )
    session.add_all(
        SavedView(user_id=user.id, name=name, params=params) for name, params in presets
    )


async def _seed_import_batch(
    rng: random.Random,
    session: AsyncSession,
    user: User,
    checking: Account,
    categories: dict[str, Category],
    today: date,
) -> None:
    previous_month = add_months(today.replace(day=1), -1)
    last_day = calendar.monthrange(previous_month.year, previous_month.month)[1]
    samples: list[tuple[str, int, str, int]] = []
    for category_name in ("Transport", "Groceries", "Shopping"):
        lo, hi = AMOUNT_RANGES[category_name]
        description = rng.choice(MERCHANTS[category_name]).upper()
        if category_name in ("Transport", "Groceries"):
            description = f"{description} {rng.randint(100, 999)}"
        samples.append((description, rng.randint(lo, hi), category_name, rng.randint(1, last_day)))

    content = "Date,Description,Amount\n" + "\n".join(
        f"{previous_month.replace(day=day).isoformat()},{desc},-{amount / 100:.2f}"
        for desc, amount, _cat, day in samples
    )
    committed_at = datetime(
        previous_month.year,
        previous_month.month,
        last_day,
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
        tx_date = previous_month.replace(day=day)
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
