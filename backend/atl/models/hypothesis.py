import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atl.database import Base


class HypothesisSnapshot(Base):
    __tablename__ = "hypothesis_snapshots"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id"), nullable=False
    )
    after_turn_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("turns.id"), nullable=False
    )
    ranked_hypotheses: Mapped[list] = mapped_column(JSON, default=list)
    evidence_used: Mapped[list] = mapped_column(JSON, default=list)
    contradictory_evidence: Mapped[list] = mapped_column(JSON, default=list)
    missing_evidence: Mapped[list] = mapped_column(JSON, default=list)
    recommended_next_step: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    response_confidence: Mapped[str] = mapped_column(String(20), default="low")
    reasoning_trace: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    contradictions: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    # Relationships
    session: Mapped["Session"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Session", back_populates="snapshots"
    )
    after_turn: Mapped["Turn"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Turn"
    )
    feedback: Mapped[list["Feedback"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Feedback", back_populates="snapshot"
    )
