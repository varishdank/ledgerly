from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.security import hash_password
from app.db.session import SessionFactory
from app.models import Account, Budget, Category, GoalContribution, SavingsGoal, Transaction, User
from app.models.enums import AccountType, GoalStatus, TransactionKind
from app.repositories.categories import DEFAULT_CATEGORIES, CategoryRepository

log = structlog.get_logger("ledgerly.seed")

DEMO_ACCOUNTS = (
    ("Everyday Checking", AccountType.CHECKING, 420_000),
    ("High-Yield Savings", AccountType.SAVINGS, 1_250_000),
    ("Wallet", AccountType.CASH, 18_000),
    ("Travel Card", AccountType.CREDIT_CARD, -64_000),
)

DEMO_TRANSACTIONS = (
    ("Groceries", 8_421, "Whole Foods Market", 7),
    ("Dining", 2_450, "Blue Bottle Coffee", 6),
    ("Transport", 3_200, "Metro reload", 5),
    ("Shopping", 5_900, "Uniqlo", 4),
    ("Groceries", 6_110, "Trader Joe's", 3),
    ("Dining", 4_780, "Nopa Kitchen", 2),
    ("Groceries", 7_640, "Safeway", 1),
    ("Transport", 1_850, "Lyft", 0),
)

DEMO_INCOME = (
    ("Salary", 620_000, "Acme Corp payroll", 6),
    ("Freelance", 85_000, "Design retainer", 2),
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
        base_currency="USD",
        timezone="America/New_York",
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
            currency="USD",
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
    for index, (category_name, amount, description, days_ago) in enumerate(DEMO_TRANSACTIONS):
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

    for category_name, amount, description, days_ago in DEMO_INCOME:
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
        status=GoalStatus.ACTIVE,
    )
    emergency = SavingsGoal(
        user_id=user.id,
        name="Emergency fund",
        target_minor=1_000_000,
        deadline=today + timedelta(days=365),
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


__all__ = ["DEFAULT_CATEGORIES", "seed_demo_if_needed"]
