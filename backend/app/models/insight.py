from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, CreatedAt, Money, money_check

if TYPE_CHECKING:
    from app.models.user import User


class AIInsight(Base):
    __tablename__ = "ai_insights"
    __table_args__ = (
        Index(None, "user_id", "is_dismissed", "created_at"),
        Index("uq_ai_insights_user_condition", "user_id", "condition_key", unique=True),
        money_check("potential_savings"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    insight_type: Mapped[str] = mapped_column(String(80))
    severity: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    condition_key: Mapped[str | None] = mapped_column(String(200))
    calculation: Mapped[str | None] = mapped_column(Text)
    potential_savings: Mapped[Money | None]
    action_payload_json: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    is_dismissed: Mapped[bool] = mapped_column(Boolean(create_constraint=True, name="is_dismissed_bool"), server_default=false())
    created_at: Mapped[CreatedAt]
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="ai_insights")
