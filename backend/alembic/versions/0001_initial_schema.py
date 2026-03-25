"""Initial schema — all core tables

Revision ID: 0001
Revises:
Create Date: 2026-03-14 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSON, UUID

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # sessions
    op.create_table(
        "sessions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("source_type", sa.String(50), nullable=False),
        sa.Column("case_id", sa.String(200), nullable=True),
        sa.Column("product_version", sa.String(20), nullable=False),
        sa.Column("deployment_mode", sa.String(50), nullable=False),
        sa.Column("scenario_type", sa.String(50), nullable=False),
        sa.Column("issue_mode", sa.String(50), nullable=True),
        sa.Column("peer_ip", sa.String(50), nullable=True),
        sa.Column("was_working_before", sa.Boolean(), nullable=True),
        sa.Column("change_observed", sa.Boolean(), nullable=True),
        sa.Column("change_type", sa.String(50), nullable=True),
        sa.Column("issue_start_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("business_impact", sa.Text(), nullable=True),
        sa.Column("ike_version", sa.String(20), nullable=True),
        sa.Column("session_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("session_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome_label", sa.String(200), nullable=True),
        sa.Column("outcome_issue_class", sa.String(200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    # turns
    op.create_table(
        "turns",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            UUID(as_uuid=True),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence_number", sa.Integer(), nullable=False),
        sa.Column("device_role", sa.String(50), nullable=True),
        sa.Column("host_identifier", sa.String(200), nullable=True),
        sa.Column("raw_command", sa.Text(), nullable=False),
        sa.Column("raw_output", sa.Text(), nullable=False),
        sa.Column("normalized_output", sa.Text(), nullable=True),
        sa.Column("canonical_command_family", sa.String(100), nullable=True),
        sa.Column("parser_status", sa.String(50), nullable=False),
        sa.Column("parser_version", sa.String(50), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("replay_order", sa.Integer(), nullable=False),
    )
    op.create_index("ix_turns_session_id", "turns", ["session_id"])
    op.create_index("ix_turns_sequence_number", "turns", ["session_id", "sequence_number"])

    # signals
    op.create_table(
        "signals",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "turn_id",
            UUID(as_uuid=True),
            sa.ForeignKey("turns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("signal_name", sa.String(200), nullable=False),
        sa.Column("signal_value", sa.Text(), nullable=False),
        sa.Column("value_type", sa.String(50), nullable=False),
        sa.Column("confidence", sa.String(20), nullable=False),
        sa.Column("extractor", sa.String(100), nullable=False),
        sa.Column("version_applicability", sa.String(200), nullable=True),
        sa.Column("supersedes_signal_id", UUID(as_uuid=True), nullable=True),
    )
    op.create_index("ix_signals_turn_id", "signals", ["turn_id"])

    # hypothesis_snapshots
    op.create_table(
        "hypothesis_snapshots",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            UUID(as_uuid=True),
            sa.ForeignKey("sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "after_turn_id",
            UUID(as_uuid=True),
            sa.ForeignKey("turns.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ranked_hypotheses", JSON(), nullable=False),
        sa.Column("evidence_used", JSON(), nullable=False),
        sa.Column("contradictory_evidence", JSON(), nullable=False),
        sa.Column("missing_evidence", JSON(), nullable=False),
        sa.Column("recommended_next_step", JSON(), nullable=True),
        sa.Column("citations", JSON(), nullable=False),
        sa.Column("response_confidence", sa.String(20), nullable=False),
        sa.Column("reasoning_trace", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_hypothesis_snapshots_session_id", "hypothesis_snapshots", ["session_id"])

    # feedback
    op.create_table(
        "feedback",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "snapshot_id",
            UUID(as_uuid=True),
            sa.ForeignKey("hypothesis_snapshots.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("feedback_level", sa.String(50), nullable=False),
        sa.Column("useful", sa.Boolean(), nullable=True),
        sa.Column("followed", sa.Boolean(), nullable=True),
        sa.Column("correct_direction", sa.Boolean(), nullable=True),
        sa.Column("redundant", sa.Boolean(), nullable=True),
        sa.Column("wrong", sa.Boolean(), nullable=True),
        sa.Column("missing_evidence_note", sa.Text(), nullable=True),
        sa.Column("likely_root_cause", sa.Text(), nullable=True),
        sa.Column("confidence_in_atl", sa.String(20), nullable=True),
        sa.Column("overall_usefulness", sa.Integer(), nullable=True),
        sa.Column("major_miss_category", sa.String(100), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_feedback_snapshot_id", "feedback", ["snapshot_id"])

    # knowledge_chunks
    op.create_table(
        "knowledge_chunks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("source_type", sa.String(100), nullable=False),
        sa.Column("source_id", sa.String(200), nullable=False),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("version_applicability", JSON(), nullable=False),
        sa.Column("topology_applicability", JSON(), nullable=False),
        sa.Column("device_role_applicability", JSON(), nullable=False),
        sa.Column("issue_classes", JSON(), nullable=False),
        sa.Column("trust_score", sa.Float(), nullable=False),
        sa.Column("last_reviewed", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("knowledge_chunks")
    op.drop_table("feedback")
    op.drop_table("hypothesis_snapshots")
    op.drop_table("signals")
    op.drop_table("turns")
    op.drop_table("sessions")
    op.execute("DROP EXTENSION IF EXISTS vector")
