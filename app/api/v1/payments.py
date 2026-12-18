import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.payment import PaymentCreate, PaymentResponse
from app.services.payment_service import (
    cancel_payment,
    confirm_payment,
    list_group_payments,
    record_payment,
    reject_payment,
)


router = APIRouter(tags=["Payments"])


@router.post(
    "/groups/{group_id}/payments",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_payment(
    group_id: uuid.UUID,
    payment_data: PaymentCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Record a pending payment from the logged-in user."""
    return record_payment(
        db,
        group_id=group_id,
        user_id=current_user.id,
        payment_data=payment_data,
    )


@router.get(
    "/groups/{group_id}/payments",
    response_model=list[PaymentResponse],
)
def get_payments(
    group_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List a group's payments."""
    return list_group_payments(
        db,
        group_id=group_id,
        user_id=current_user.id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/groups/{group_id}/payments/{payment_id}/confirm",
    response_model=PaymentResponse,
)
def confirm_group_payment(
    group_id: uuid.UUID,
    payment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Confirm a pending payment received by the logged-in user."""
    return confirm_payment(
        db,
        group_id=group_id,
        payment_id=payment_id,
        user_id=current_user.id,
    )

@router.post(
    "/groups/{group_id}/payments/{payment_id}/reject",
    response_model=PaymentResponse,
)
def reject_group_payment(
    group_id: uuid.UUID,
    payment_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Reject a pending payment addressed to the logged-in user."""
    return reject_payment(
        db,
        group_id=group_id,
        payment_id=payment_id,
        user_id=current_user.id,
    )


@router.post("/groups/{group_id}/payments/{payment_id}/cancel", response_model=PaymentResponse)
def cancel_group_payment(group_id: uuid.UUID, payment_id: uuid.UUID,
                         db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Cancel an unconfirmed payment; the status becomes rejected."""
    return cancel_payment(db, group_id=group_id, payment_id=payment_id, user_id=current_user.id)
