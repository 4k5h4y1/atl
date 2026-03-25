import uuid
from typing import Optional

from pydantic import BaseModel, ConfigDict


class SignalResponse(BaseModel):
    id: uuid.UUID
    turn_id: uuid.UUID
    signal_name: str
    signal_value: str
    value_type: str
    confidence: str
    extractor: str
    version_applicability: Optional[str]
    supersedes_signal_id: Optional[uuid.UUID]

    model_config = ConfigDict(from_attributes=True)
