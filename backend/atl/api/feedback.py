from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atl.auth import require_api_key
from atl.database import get_db
from atl.models.feedback import Feedback
from atl.models.hypothesis import HypothesisSnapshot
from atl.schemas.feedback import FeedbackCreate, FeedbackResponse

log = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/api/v1",
    tags=["feedback"],
    dependencies=[Depends(require_api_key)],
)


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def submit_feedback(
    payload: FeedbackCreate,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Submit feedback for a hypothesis snapshot."""
    # Verify the snapshot exists
    snap_result = await db.execute(
        select(HypothesisSnapshot).where(HypothesisSnapshot.id == payload.snapshot_id)
    )
    if snap_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")

    fb = Feedback(**payload.model_dump())
    db.add(fb)
    await db.flush()
    await db.refresh(fb)
    log.info("feedback_submitted", feedback_id=str(fb.id), snapshot_id=str(fb.snapshot_id))
    return FeedbackResponse.model_validate(fb)
