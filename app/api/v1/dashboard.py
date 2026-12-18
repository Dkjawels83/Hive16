import uuid

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import DashboardResponse
from app.services.analytics_service import dashboard


router = APIRouter(tags=["Dashboard"])


@router.get("/groups/{group_id}/dashboard", response_model=DashboardResponse)
def get_dashboard(group_id: uuid.UUID, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    return dashboard(db, group_id=group_id, user_id=user.id)
