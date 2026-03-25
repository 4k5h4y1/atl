import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atl.auth import require_api_key
from atl.database import get_db
from atl.models.session import Session
from atl.models.turn import Turn
from atl.schemas.turn import TurnResponse

router = APIRouter(
    prefix="/api/v1/sessions",
    tags=["turns"],
    dependencies=[Depends(require_api_key)],
)


@router.get("/{session_id}/turns", response_model=list[TurnResponse])
async def list_turns(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return all turns for a session, ordered by sequence number."""
    # Verify session exists
    session_result = await db.execute(select(Session).where(Session.id == session_id))
    if session_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Session not found")

    result = await db.execute(
        select(Turn)
        .where(Turn.session_id == session_id)
        .order_by(Turn.sequence_number)
    )
    turns = result.scalars().all()
    return [TurnResponse.model_validate(t) for t in turns]


@router.get("/{session_id}/turns/{sequence_number}", response_model=TurnResponse)
async def get_turn(
    session_id: uuid.UUID,
    sequence_number: int,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return a specific turn by session ID and sequence number."""
    session_result = await db.execute(select(Session).where(Session.id == session_id))
    if session_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Session not found")

    result = await db.execute(
        select(Turn).where(
            Turn.session_id == session_id,
            Turn.sequence_number == sequence_number,
        )
    )
    turn = result.scalar_one_or_none()
    if turn is None:
        raise HTTPException(status_code=404, detail="Turn not found")
    return TurnResponse.model_validate(turn)
