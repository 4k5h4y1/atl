import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atl.database import Base


class Turn(Base):
    __tablename__ = "turns"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("sessions.id"), nullable=False
    )
    sequence_number: Mapped[int] = mapped_column(Integer, nullable=False)
    device_role: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )  # gateway, management, unknown
    host_identifier: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    raw_command: Mapped[str] = mapped_column(Text)
    raw_output: Mapped[str] = mapped_column(Text)
    normalized_output: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    canonical_command_family: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    parser_status: Mapped[str] = mapped_column(
        String(50), default="unparsed"
    )  # parsed, partial, unparsed, unsupported
    parser_version: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    replay_order: Mapped[int] = mapped_column(Integer, nullable=False)

    # Relationships
    session: Mapped["Session"] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Session", back_populates="turns"
    )
    signals: Mapped[list["Signal"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Signal", back_populates="turn"
    )
