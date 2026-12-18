from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.expenses import router as expenses_router
from app.api.v1.groups import router as groups_router
from app.api.v1.users import router as users_router
from app.api.v1.settlements import router as settlements_router
from app.api.v1.payments import router as payments_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.analytics import router as analytics_router
api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth_router)
api_router.include_router(users_router)
api_router.include_router(groups_router)
api_router.include_router(expenses_router)
api_router.include_router(settlements_router)
api_router.include_router(payments_router)
api_router.include_router(dashboard_router)
api_router.include_router(analytics_router)
