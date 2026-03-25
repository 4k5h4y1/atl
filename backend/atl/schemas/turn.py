import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class TurnResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    sequence_number: int
    device_role: Optional[str]
    host_identifier: Optional[str]
    raw_command: str
    raw_output: str
    normalized_output: Optional[str]
    canonical_command_family: Optional[str]
    parser_status: str
    parser_version: Optional[str]
    timestamp: Optional[datetime]
    replay_order: int

    model_config = ConfigDict(from_attributes=True)
