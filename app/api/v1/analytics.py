import uuid
from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.analytics import AnalyticsResponse
from app.services.analytics_service import analytics


router = APIRouter(tags=["Analytics"])


@router.get("/groups/{group_id}/analytics", response_model=AnalyticsResponse)
def get_analytics(group_id: uuid.UUID, from_date: date | None = None, to_date: date | None = None,
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Spending by category and month, including completed cycles."""
    return analytics(db, group_id=group_id, user_id=user.id, from_date=from_date, to_date=to_date)
