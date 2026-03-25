import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Float, JSON, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from atl.database import Base


class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_type: Mapped[str] = mapped_column(
        String(100)
    )  # sk_article, case_note, troubleshooting_guide, jira_ticket
    source_id: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(500))
    content: Mapped[str] = mapped_column(Text)
    version_applicability: Mapped[list] = mapped_column(JSON, default=list)
    topology_applicability: Mapped[list] = mapped_column(JSON, default=list)
    device_role_applicability: Mapped[list] = mapped_column(JSON, default=list)
    issue_classes: Mapped[list] = mapped_column(JSON, default=list)
    trust_score: Mapped[float] = mapped_column(Float, default=0.5)
    last_reviewed: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # embedding column will be added via pgvector in a future migration
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
