from fastapi import APIRouter

from app.api.v1 import (
    accounts,
    analytics,
    auth,
    budgets,
    categories,
    exports,
    goals,
    imports,
    tags,
    transactions,
    users,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(accounts.router)
api_router.include_router(categories.router)
api_router.include_router(tags.router)
api_router.include_router(transactions.router)
api_router.include_router(analytics.router)
api_router.include_router(budgets.router)
api_router.include_router(goals.router)
api_router.include_router(imports.router)
api_router.include_router(exports.router)
