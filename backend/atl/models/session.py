import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, DateTime, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from atl.database import Base


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_type: Mapped[str] = mapped_column(String(50))  # paste, upload, import, benchmark
    case_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    product_version: Mapped[str] = mapped_column(String(20))  # R81.10, etc.
    deployment_mode: Mapped[str] = mapped_column(String(50))  # standalone, distributed
    scenario_type: Mapped[str] = mapped_column(String(50), default="site_to_site")
    issue_mode: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )  # tunnel_down, traffic_failure, intermittent
    peer_ip: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    was_working_before: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    change_observed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    change_type: Mapped[Optional[str]] = mapped_column(
        String(50), nullable=True
    )  # config, device, wan_link, firmware, other, unknown
    issue_start_time: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    business_impact: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ike_version: Mapped[Optional[str]] = mapped_column(
        String(20), nullable=True
    )  # ikev1, ikev2, unknown
    session_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    session_end: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    outcome_label: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    outcome_issue_class: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    turns: Mapped[list["Turn"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "Turn", back_populates="session", order_by="Turn.sequence_number"
    )
    snapshots: Mapped[list["HypothesisSnapshot"]] = relationship(  # type: ignore[name-defined]  # noqa: F821
        "HypothesisSnapshot", back_populates="session"
    )
