import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SessionCreate(BaseModel):
    source_type: str
    case_id: Optional[str] = None
    product_version: str = "unknown"
    deployment_mode: str = "unknown"
    scenario_type: str = "site_to_site"
    transcript_text: str  # raw transcript content


class SessionUpdate(BaseModel):
    peer_ip: Optional[str] = None
    was_working_before: Optional[bool] = None
    change_observed: Optional[bool] = None
    change_type: Optional[str] = None
    issue_start_time: Optional[datetime] = None
    business_impact: Optional[str] = None
    issue_mode: Optional[str] = None
    ike_version: Optional[str] = None
    product_version: Optional[str] = None
    deployment_mode: Optional[str] = None


class SessionResponse(BaseModel):
    id: uuid.UUID
    source_type: str
    case_id: Optional[str]
    product_version: str
    deployment_mode: str
    scenario_type: str
    issue_mode: Optional[str]
    peer_ip: Optional[str]
    was_working_before: Optional[bool]
    change_observed: Optional[bool]
    change_type: Optional[str]
    issue_start_time: Optional[datetime]
    business_impact: Optional[str]
    ike_version: Optional[str]
    session_start: datetime
    session_end: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    turn_count: int = 0

    model_config = ConfigDict(from_attributes=True)
