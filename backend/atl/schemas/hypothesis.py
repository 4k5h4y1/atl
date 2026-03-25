import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, computed_field


class RankedHypothesis(BaseModel):
    """A single ranked hypothesis in a snapshot."""

    rank: int
    hypothesis_id: str
    label: str
    confidence: str  # high, medium, low
    supporting_signals: list[str] = []
    contradicting_signals: list[str] = []
    probability_estimate: Optional[float] = None
    notes: Optional[str] = None


class RecommendedNextStep(BaseModel):
    """The recommended diagnostic next step."""

    command_family: str
    command_hint: Optional[str] = None
    rationale: str
    expected_signals: list[str] = []
    target_device_role: Optional[str] = None


class Citation(BaseModel):
    """A knowledge-base citation backing a claim."""

    chunk_id: str
    source_type: str
    source_id: str
    title: str
    relevance: str


class HypothesisSnapshotResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    after_turn_id: uuid.UUID
    ranked_hypotheses: list[Any]
    evidence_used: list[Any]
    contradictory_evidence: list[Any]
    missing_evidence: list[Any]
    recommended_next_step: Optional[Any]
    citations: list[Any]
    response_confidence: str
    reasoning_trace: Optional[str]
    contradictions: list[Any] = []
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

    @computed_field  # type: ignore[misc]
    @property
    def summary(self) -> Optional[str]:
        """One-line 'here is what I think is happening' summary for quick scanning."""
        from atl.reasoning.narrative import build_analysis_summary
        return build_analysis_summary(self.ranked_hypotheses or [])
