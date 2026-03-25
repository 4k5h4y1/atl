import uuid
from datetime import datetime, timezone
from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from atl.auth import require_api_key
from atl.database import get_db
from atl.ingestion.session_builder import SessionBuilder
from atl.models.session import Session
from atl.models.turn import Turn
from atl.schemas.session import SessionCreate, SessionResponse, SessionUpdate

log = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/sessions",
    tags=["sessions"],
    dependencies=[Depends(require_api_key)],
)


@router.post("", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session(
    payload: SessionCreate,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Create a new diagnostic session.

    Accepts a raw transcript and session metadata. Runs the ingestion
    pipeline synchronously to parse turns and extract metadata, then
    persists the session and all turns.
    """
    # --- Run ingestion pipeline (CPU-bound but fast enough for sync) ---
    builder = SessionBuilder()
    built = builder.build(payload.transcript_text)

    # Prefer ingestion-extracted values; caller-supplied values override
    # "unknown" defaults but ingestion wins over explicit "unknown".
    product_version = (
        payload.product_version
        if payload.product_version not in ("unknown", "")
        else built.product_version
    )
    deployment_mode = (
        payload.deployment_mode
        if payload.deployment_mode not in ("unknown", "")
        else built.deployment_mode
    )
    scenario_type = payload.scenario_type or built.scenario_type

    # --- Persist session ---
    session = Session(
        source_type=payload.source_type,
        case_id=payload.case_id,
        product_version=product_version,
        deployment_mode=deployment_mode,
        scenario_type=scenario_type,
        peer_ip=built.peer_ip,
        ike_version=built.ike_version,
        issue_mode=built.issue_mode,
    )
    db.add(session)
    await db.flush()
    await db.refresh(session)
    log.info(
        "session_created",
        session_id=str(session.id),
        turn_count=len(built.turns),
        product_version=product_version,
    )

    # --- Persist turns ---
    for raw_turn in built.turns:
        turn = Turn(
            session_id=session.id,
            sequence_number=raw_turn.sequence_number,
            replay_order=raw_turn.sequence_number,
            device_role=raw_turn.device_role,
            host_identifier=raw_turn.host_identifier,
            raw_command=raw_turn.raw_command,
            raw_output=raw_turn.raw_output,
            parser_status="unparsed",
        )
        db.add(turn)

    await db.flush()
    await db.refresh(session)

    response = SessionResponse.model_validate(session)
    response.turn_count = len(built.turns)
    return response


@router.get("", response_model=list[SessionResponse])
async def list_sessions(
    db: AsyncSession = Depends(get_db),
    limit: int = 50,
    offset: int = 0,
) -> Any:
    """Return a paginated list of sessions, newest first."""
    result = await db.execute(
        select(Session).order_by(Session.created_at.desc()).limit(limit).offset(offset)
    )
    sessions = result.scalars().all()

    responses: list[SessionResponse] = []
    for s in sessions:
        count_result = await db.execute(
            select(func.count()).where(Turn.session_id == s.id)
        )
        turn_count = count_result.scalar() or 0
        resp = SessionResponse.model_validate(s)
        resp.turn_count = turn_count
        responses.append(resp)

    return responses


@router.get("/{session_id}", response_model=SessionResponse)
async def get_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return a single session by ID."""
    result = await db.execute(select(Session).where(Session.id == session_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    count_result = await db.execute(
        select(func.count()).where(Turn.session_id == session_id)
    )
    turn_count = count_result.scalar() or 0
    resp = SessionResponse.model_validate(session)
    resp.turn_count = turn_count
    return resp


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a session and all related data (cascade)."""
    result = await db.execute(select(Session).where(Session.id == session_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")
    await db.delete(session)
    log.info("session_deleted", session_id=str(session_id))


@router.post("/{session_id}/metadata", response_model=SessionResponse)
async def update_session_metadata(
    session_id: uuid.UUID,
    payload: SessionUpdate,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Update triage metadata fields on an existing session."""
    result = await db.execute(select(Session).where(Session.id == session_id))
    session = result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(session, field, value)
    session.updated_at = datetime.now(timezone.utc)

    await db.flush()
    await db.refresh(session)

    count_result = await db.execute(
        select(func.count()).where(Turn.session_id == session_id)
    )
    turn_count = count_result.scalar() or 0
    resp = SessionResponse.model_validate(session)
    resp.turn_count = turn_count
    return resp
