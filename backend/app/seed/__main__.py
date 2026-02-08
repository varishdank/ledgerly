from __future__ import annotations

import argparse
import asyncio
from uuid import UUID

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.db.session import SessionFactory
from app.models.finance import Account, Category, Tag, Transaction
from app.models.imports import ImportBatch
from app.models.planning import Budget, GoalContribution, SavingsGoal
from app.models.user import RefreshToken, User
from app.seed import seed_demo_if_needed


async def _delete_demo_workspace(user_id: UUID) -> None:
    async with SessionFactory() as session:
        # The composite currency FK on accounts blocks a plain user delete,
        # so owned rows are removed in dependency order.
        await session.execute(delete(GoalContribution).where(GoalContribution.user_id == user_id))
        await session.execute(delete(SavingsGoal).where(SavingsGoal.user_id == user_id))
        await session.execute(delete(Budget).where(Budget.user_id == user_id))
        await session.execute(delete(Transaction).where(Transaction.user_id == user_id))
        await session.execute(delete(ImportBatch).where(ImportBatch.user_id == user_id))
        await session.execute(delete(Tag).where(Tag.user_id == user_id))
        await session.execute(delete(Category).where(Category.user_id == user_id))
        await session.execute(delete(Account).where(Account.user_id == user_id))
        await session.execute(delete(RefreshToken).where(RefreshToken.user_id == user_id))
        await session.execute(delete(User).where(User.id == user_id))
        await session.commit()


async def reset_demo() -> None:
    settings = get_settings()
    async with SessionFactory() as session:
        user_id = await session.scalar(
            select(User.id).where(User.email == settings.demo_email.lower())
        )
    if user_id is not None:
        await _delete_demo_workspace(user_id)
        print("Removed the existing demo workspace.")
    else:
        print("No demo workspace to remove.")
    await seed_demo_if_needed(settings)
    print(f"Demo workspace reseeded for {settings.demo_email}.")


async def ensure_demo() -> None:
    settings = get_settings()
    async with SessionFactory() as session:
        existing = await session.scalar(
            select(User.id).where(User.email == settings.demo_email.lower())
        )
    if existing is None:
        await seed_demo_if_needed(settings)
        print(f"Demo workspace seeded for {settings.demo_email}.")
    else:
        print("Demo workspace already exists.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Manage the Ledgerly demo workspace.")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Delete the existing demo user and reseed a fresh workspace.",
    )
    args = parser.parse_args()
    asyncio.run(reset_demo() if args.reset else ensure_demo())


if __name__ == "__main__":
    main()
