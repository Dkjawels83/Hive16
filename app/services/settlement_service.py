import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import Date, Uuid, bindparam, text
from sqlalchemy.orm import Session

from app.schemas.settlement import MemberBalanceResponse

from app.calculators.debt_simplifier import simplify_debts
from app.schemas.settlement import (
    SettlementPreviewResponse,
    TransferProposalResponse,
)

IST = ZoneInfo("Asia/Kolkata")


def get_group_balances(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
) -> list[MemberBalanceResponse]:
    """
    Calculate current balances from expenses and confirmed payments.

    A positive balance means the member should receive money.
    A negative balance means the member needs to pay money.
    """
    today = datetime.now(IST).date()

    statement = text(
        """
        WITH authorized AS (
            SELECT 1
            FROM group_members
            WHERE group_id = :group_id
              AND user_id = :user_id
              AND joined_date <= :today
              AND left_date IS NULL
            LIMIT 1
        ),
        expense_paid AS (
            SELECT member_id, SUM(amount) AS amount FROM (
                SELECT e.paid_by_member_id AS member_id, e.total_amount AS amount
                FROM expenses e
                WHERE e.group_id = :group_id
                  AND NOT EXISTS (SELECT 1 FROM expense_contributions ec WHERE ec.expense_id = e.id)
                  AND NOT EXISTS (SELECT 1 FROM settlement_expenses se JOIN settlements s ON s.id = se.settlement_id WHERE se.expense_id = e.id AND s.status = 'closed')
                UNION ALL
                SELECT ec.member_id, ec.amount
                FROM expense_contributions ec JOIN expenses e ON e.id = ec.expense_id
                WHERE e.group_id = :group_id
                  AND NOT EXISTS (SELECT 1 FROM settlement_expenses se JOIN settlements s ON s.id = se.settlement_id WHERE se.expense_id = e.id AND s.status = 'closed')
            ) paid GROUP BY member_id
        ),
        expense_shares AS (
            SELECT es.member_id,
                   SUM(es.amount) AS amount
            FROM expense_splits AS es
            JOIN expense_items AS ei ON ei.id = es.expense_item_id
            JOIN expenses AS e ON e.id = ei.expense_id
            WHERE e.group_id = :group_id
              AND NOT EXISTS (
                  SELECT 1 FROM settlement_expenses se
                  JOIN settlements s ON s.id = se.settlement_id
                  WHERE se.expense_id = e.id AND s.status = 'closed'
              )
            GROUP BY es.member_id
        ),
        sent AS (
            SELECT payer_member_id AS member_id,
                   SUM(amount) AS amount
            FROM payments
            WHERE group_id = :group_id
              AND status = 'confirmed'
              AND NOT EXISTS (
                  SELECT 1 FROM settlement_payments sp
                  JOIN settlements s ON s.id = sp.settlement_id
                  WHERE sp.payment_id = payments.id AND s.status = 'closed'
              )
            GROUP BY payer_member_id
        ),
        received AS (
            SELECT receiver_member_id AS member_id,
                   SUM(amount) AS amount
            FROM payments
            WHERE group_id = :group_id
              AND status = 'confirmed'
              AND NOT EXISTS (
                  SELECT 1 FROM settlement_payments sp
                  JOIN settlements s ON s.id = sp.settlement_id
                  WHERE sp.payment_id = payments.id AND s.status = 'closed'
              )
            GROUP BY receiver_member_id
        )
        SELECT
            gm.id AS member_id,
            gm.user_id,
            COALESCE(u.name, gm.guest_name) AS name,
            gm.role,
            COALESCE(ep.amount, 0) AS expenses_paid,
            COALESCE(es.amount, 0) AS expense_share,
            COALESCE(s.amount, 0) AS payments_sent,
            COALESCE(r.amount, 0) AS payments_received
        FROM group_members AS gm
        LEFT JOIN users AS u ON u.id = gm.user_id
        LEFT JOIN expense_paid AS ep ON ep.member_id = gm.id
        LEFT JOIN expense_shares AS es ON es.member_id = gm.id
        LEFT JOIN sent AS s ON s.member_id = gm.id
        LEFT JOIN received AS r ON r.member_id = gm.id
        WHERE gm.group_id = :group_id
          AND EXISTS (SELECT 1 FROM authorized)
        ORDER BY gm.joined_date, gm.id
        """
    ).bindparams(
        bindparam("group_id", type_=Uuid()),
        bindparam("user_id", type_=Uuid()),
        bindparam("today", type_=Date()),
    )

    rows = db.execute(
        statement,
        {
            "group_id": group_id,
            "user_id": user_id,
            "today": today,
        },
    ).mappings().all()

    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Group not found",
        )

    balances = []

    for row in rows:
        expenses_paid = Decimal(str(row["expenses_paid"])).quantize(Decimal("0.01"))
        expense_share = Decimal(str(row["expense_share"])).quantize(Decimal("0.01"))
        payments_sent = Decimal(str(row["payments_sent"])).quantize(Decimal("0.01"))
        payments_received = Decimal(str(row["payments_received"])).quantize(Decimal("0.01"))

        net_balance = (
            expenses_paid
            - expense_share
            + payments_sent
            - payments_received
        )

        balances.append(
            MemberBalanceResponse(
                member_id=row["member_id"],
                user_id=row["user_id"],
                name=row["name"],
                role=row["role"],
                expenses_paid=expenses_paid,
                expense_share=expense_share,
                payments_sent=payments_sent,
                payments_received=payments_received,
                net_balance=net_balance,
            )
        )

    total_balance = sum(
        (balance.net_balance for balance in balances),
        Decimal("0.00"),
    )

    if total_balance != Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Group balances are inconsistent; review the financial records",
        )

    return balances

def get_settlement_preview(
    db: Session,
    *,
    group_id: uuid.UUID,
    user_id: uuid.UUID,
) -> SettlementPreviewResponse:
    """Preview transfers for the group's current balances."""
    balances = get_group_balances(
        db,
        group_id=group_id,
        user_id=user_id,
    )

    balance_map = {
        balance.member_id: balance.net_balance
        for balance in balances
    }

    try:
        proposals = simplify_debts(balance_map)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Unable to generate transfers from the current balances",
        ) from exc

    return SettlementPreviewResponse(
        group_id=group_id,
        balances=balances,
        transfers=[
            TransferProposalResponse(
                payer_member_id=proposal.payer_member_id,
                receiver_member_id=proposal.receiver_member_id,
                amount=proposal.amount,
            )
            for proposal in proposals
        ],
    )
