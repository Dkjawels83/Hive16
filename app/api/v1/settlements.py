import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.settlement import HisaabResponse, HisaabSummaryResponse, SettlementPreviewResponse
from app.services.settlement_service import get_settlement_preview
from app.services.hisaab_service import complete_hisaab, get_hisaab, list_hisaab


router = APIRouter(tags=["Settlements"])


@router.get(
    "/groups/{group_id}/settlement-preview",
    response_model=SettlementPreviewResponse,
)
def preview_group_settlement(
    group_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Preview suggested transfers for current group balances."""
    return get_settlement_preview(
        db,
        group_id=group_id,
        user_id=current_user.id,
    )


@router.post("/groups/{group_id}/settlements/complete", response_model=HisaabResponse,
             status_code=status.HTTP_201_CREATED)
def complete_group_hisaab(group_id: uuid.UUID, db: Session = Depends(get_db),
                          current_user: User = Depends(get_current_user)):
    """Manually finish the current cycle and reset balances for the next one.

    This records the user's declaration; it does not move money or claim
    a payment has been verified. Requires owner or admin access.
    """
    return complete_hisaab(db, group_id=group_id, user_id=current_user.id)


@router.get("/groups/{group_id}/settlements", response_model=list[HisaabSummaryResponse])
def settlement_history(group_id: uuid.UUID, limit: int = Query(20, ge=1, le=100),
                       offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                       current_user: User = Depends(get_current_user)):
    """List completed hisaabs visible to current group members."""
    return list_hisaab(db, group_id=group_id, user_id=current_user.id, limit=limit, offset=offset)


@router.get("/groups/{group_id}/settlements/{settlement_id}", response_model=HisaabResponse)
def settlement_history_detail(group_id: uuid.UUID, settlement_id: uuid.UUID,
                              db: Session = Depends(get_db),
                              current_user: User = Depends(get_current_user)):
    """Return the stored snapshot of a completed hisaab."""
    return get_hisaab(db, group_id=group_id, settlement_id=settlement_id, user_id=current_user.id)
