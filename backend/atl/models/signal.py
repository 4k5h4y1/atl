import uuid
from typing import Optional

from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atl.database import Base


class Signal(Base):
    __tablename__ = "signals"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    turn_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("turns.id"), nullable=False
    )
    signal_name: Mapped[str] = mapped_column(
        String(200), nullable=False
    )  # e.g. "ike.phase1_sa_present"
    signal_value: Mapped[str] = mapped_column(Text, nullable=False)
    value_type: Mapped[str] = mapped_column(String(50))  # boolean, string, numeric, enum
    confidence: Mapped[str] = mapped_column(String(20))  # high, medium, low
    extractor: Mapped[str] = mapped_column(String(100))  # parser module name
    version_applicability: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    supersedes_signal_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    # Relationships
    turn: Mapped["Turn"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Turn", back_populates="signals"
    )
