import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atl.database import Base


class Feedback(Base):
    __tablename__ = "feedback"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    snapshot_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("hypothesis_snapshots.id"), nullable=False
    )
    feedback_level: Mapped[str] = mapped_column(String(50))  # recommendation, session
    useful: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    followed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    correct_direction: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    redundant: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    wrong: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    missing_evidence_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    likely_root_cause: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confidence_in_atl: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    overall_usefulness: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    major_miss_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    snapshot: Mapped["HypothesisSnapshot"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "HypothesisSnapshot", back_populates="feedback"
    )
