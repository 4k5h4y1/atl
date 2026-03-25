import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class FeedbackCreate(BaseModel):
    snapshot_id: uuid.UUID
    feedback_level: str  # recommendation or session
    useful: Optional[bool] = None
    followed: Optional[bool] = None
    correct_direction: Optional[bool] = None
    redundant: Optional[bool] = None
    wrong: Optional[bool] = None
    missing_evidence_note: Optional[str] = None
    likely_root_cause: Optional[str] = None
    confidence_in_atl: Optional[str] = None
    overall_usefulness: Optional[int] = None
    major_miss_category: Optional[str] = None
    note: Optional[str] = None


class FeedbackResponse(BaseModel):
    id: uuid.UUID
    snapshot_id: uuid.UUID
    feedback_level: str
    useful: Optional[bool]
    followed: Optional[bool]
    correct_direction: Optional[bool]
    redundant: Optional[bool]
    wrong: Optional[bool]
    missing_evidence_note: Optional[str]
    likely_root_cause: Optional[str]
    confidence_in_atl: Optional[str]
    overall_usefulness: Optional[int]
    major_miss_category: Optional[str]
    note: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
