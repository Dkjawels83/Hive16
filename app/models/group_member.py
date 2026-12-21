import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class GroupMember(Base):
    __tablename__ = "group_members"

    __table_args__ = (
        CheckConstraint(
            "role IN ('owner', 'admin', 'member')",
            name="ck_group_members_role",
        ),
        CheckConstraint(
            "left_date IS NULL OR left_date >= joined_date",
            name="ck_group_members_dates",
        ),
        CheckConstraint(
                """
                (
                    user_id IS NOT NULL
                    AND guest_name IS NULL
                )
                OR
                (
                    user_id IS NULL
                    AND guest_name IS NOT NULL
                    AND length(trim(guest_name)) > 0
                )
                """,
                name="ck_group_members_account_or_guest",
            ),
        # A user can have only one membership without a leaving date
        # in the same group.
        Index(
            "uq_group_members_open_membership",
            "group_id",
            "user_id",
            unique=True,
            postgresql_where=text("left_date IS NULL"),
            sqlite_where=text("left_date IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        primary_key=True,
        default=uuid.uuid4,
    )

    group_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("groups.id"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )

    role: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="member",
    )

    joined_date: Mapped[date] = mapped_column(
        Date,
        nullable=False,
    )

    left_date: Mapped[date | None] = mapped_column(
        Date,
        nullable=True,
    )

    is_hidden: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    guest_name: Mapped[str | None] = mapped_column(
    String(100),
    nullable=True,
)
