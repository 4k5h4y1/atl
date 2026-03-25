"""Analysis API endpoints — trigger reasoning engine on session turns."""

import uuid
from typing import Any

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atl.auth import require_api_key
from atl.database import get_db
from atl.models.hypothesis import HypothesisSnapshot
from atl.models.session import Session
from atl.models.signal import Signal
from atl.models.turn import Turn
from atl.parsers.dispatcher import ParserDispatcher
from atl.reasoning.engine import ReasoningEngine
from atl.schemas.hypothesis import HypothesisSnapshotResponse
from atl.state.session_state import SessionState, SessionStateManager

logger = structlog.get_logger()

router = APIRouter(
    prefix="/api/v1/sessions",
    tags=["analysis"],
    dependencies=[Depends(require_api_key)],
)

# Module-level singletons — lazy-initialised on first request to avoid
# importing the Anthropic client library at import time (which would fail
# when the package is not installed in test environments).
_engine: ReasoningEngine | None = None
_dispatcher: ParserDispatcher | None = None


def _get_engine() -> ReasoningEngine:
    global _engine
    if _engine is None:
        _engine = ReasoningEngine()
    return _engine


def _get_dispatcher() -> ParserDispatcher:
    global _dispatcher
    if _dispatcher is None:
        _dispatcher = ParserDispatcher()
    return _dispatcher


def _build_state_from_db_signals(
    session_id: str,
    db_session: Session,
    db_signals: list[Signal],
    db_turns: list[Turn],
) -> SessionState:
    """
    Reconstruct a SessionState from DB records.

    Populates environment, triage, observed signals and command history.
    """
    state = SessionStateManager.get_or_create(session_id)

    # Seed triage context from session metadata
    state.triage.issue_mode = db_session.issue_mode
    state.triage.ike_version = db_session.ike_version
    state.triage.peer_ip = db_session.peer_ip
    state.triage.was_working_before = db_session.was_working_before
    state.triage.change_type = db_session.change_type

    # Seed environment context from session metadata
    state.environment.product_version = db_session.product_version or "unknown"
    state.environment.deployment_mode = db_session.deployment_mode or "unknown"
    if state.environment.product_version != "unknown":
        state.environment.environment_confidence = "high"

    # Build command families used from turn records
    for turn in db_turns:
        if turn.canonical_command_family:
            if turn.canonical_command_family not in state.command_families_used:
                state.command_families_used.append(turn.canonical_command_family)

    # Load all signals into observed_signals
    for sig in db_signals:
        state.observed_signals[sig.signal_name] = {
            "value": sig.signal_value,
            "confidence": sig.confidence,
            "extractor": sig.extractor,
        }

    return state


async def _save_snapshot(
    db: AsyncSession,
    session_id: uuid.UUID,
    after_turn_id: uuid.UUID,
    result: dict,
) -> HypothesisSnapshot:
    """Persist a reasoning result as a HypothesisSnapshot row."""
    hypotheses_list = result.get("hypotheses", [])

    # Determine response confidence from top hypothesis
    response_confidence = "low"
    if hypotheses_list:
        top_conf = hypotheses_list[0].get("confidence_band", "low")
        response_confidence = top_conf

    snapshot = HypothesisSnapshot(
        session_id=session_id,
        after_turn_id=after_turn_id,
        ranked_hypotheses=hypotheses_list,
        evidence_used=[
            sig
            for hyp in hypotheses_list
            for sig in hyp.get("supporting_evidence", [])
        ],
        contradictory_evidence=[
            sig
            for hyp in hypotheses_list
            for sig in hyp.get("contradicting_evidence", [])
        ],
        missing_evidence=[
            ev
            for hyp in hypotheses_list
            for ev in hyp.get("missing_evidence", [])
        ],
        recommended_next_step=result.get("recommended_next_step"),
        citations=result.get("citations", []),
        response_confidence=response_confidence,
        reasoning_trace=result.get("reasoning_trace"),
        contradictions=result.get("contradictions", []),
    )
    db.add(snapshot)
    await db.commit()
    await db.refresh(snapshot)
    return snapshot


@router.post("/{session_id}/analyze", response_model=HypothesisSnapshotResponse)
async def analyze_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Trigger full transcript analysis and return a hypothesis snapshot.

    Runs the reasoning engine over all currently available signals for the
    session and persists the result as a HypothesisSnapshot.
    """
    from atl.diagnostics.events import event_bus
    trace = event_bus.new_trace(str(session_id), trigger="analyze")

    # 1. Fetch session
    try:
        event_bus.start_stage(trace.trace_id, "signal_extraction",
                              input_summary={"session_id": str(session_id)})
    except Exception:  # noqa: BLE001
        pass

    session_result = await db.execute(select(Session).where(Session.id == session_id))
    session = session_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # 2. Fetch all turns (ordered by sequence)
    turns_result = await db.execute(
        select(Turn)
        .where(Turn.session_id == session_id)
        .order_by(Turn.sequence_number)
    )
    turns = list(turns_result.scalars().all())

    if not turns:
        raise HTTPException(status_code=422, detail="Session has no turns to analyze")

    # 3. Fetch all signals for those turns
    turn_ids = [t.id for t in turns]
    signals_result = await db.execute(
        select(Signal).where(Signal.turn_id.in_(turn_ids))
    )
    signals = list(signals_result.scalars().all())

    try:
        event_bus.complete_stage(trace.trace_id, "signal_extraction",
                                 output_summary={"signals_extracted": len(signals), "turns_count": len(turns)})
    except Exception:  # noqa: BLE001
        pass

    # 4. Build state
    try:
        event_bus.start_stage(trace.trace_id, "state_update",
                              input_summary={"signals_count": len(signals)})
    except Exception:  # noqa: BLE001
        pass

    state = _build_state_from_db_signals(
        session_id=str(session_id),
        db_session=session,
        db_signals=signals,
        db_turns=turns,
    )
    current_turn = len(turns)

    try:
        event_bus.complete_stage(trace.trace_id, "state_update",
                                 output_summary={"state_signals": len(state.observed_signals)})
    except Exception:  # noqa: BLE001
        pass

    # 5. Run reasoning engine
    try:
        result = await _get_engine().analyze(state=state, current_turn=current_turn, trace_id=trace.trace_id)
    except Exception as exc:
        logger.exception("analyze_session.engine_error", session_id=str(session_id), error=str(exc))
        try:
            event_bus.fail_stage(trace.trace_id, "response_assembly", str(exc))
        except Exception:  # noqa: BLE001
            pass
        raise HTTPException(status_code=500, detail=f"Reasoning engine error: {exc}") from exc

    event_bus.complete_trace(trace.trace_id)

    # 6. Save snapshot using the last turn as the "after_turn"
    snapshot = await _save_snapshot(
        db=db,
        session_id=session_id,
        after_turn_id=turns[-1].id,
        result=result,
    )

    return HypothesisSnapshotResponse.model_validate(snapshot)


@router.post("/{session_id}/step", response_model=HypothesisSnapshotResponse)
async def step_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Advance one turn and run analysis.

    Finds the next unprocessed turn, parses its output (if not already parsed),
    extracts signals, integrates them into session state, and runs the
    reasoning engine.
    """
    from atl.diagnostics.events import event_bus
    trace = event_bus.new_trace(str(session_id), trigger="step")

    # 1. Fetch session
    session_result = await db.execute(select(Session).where(Session.id == session_id))
    session = session_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # 2. Fetch all turns ordered by sequence
    turns_result = await db.execute(
        select(Turn)
        .where(Turn.session_id == session_id)
        .order_by(Turn.sequence_number)
    )
    all_turns = list(turns_result.scalars().all())

    if not all_turns:
        raise HTTPException(status_code=422, detail="Session has no turns")

    # 3. Find the next unparsed turn (status == "unparsed")
    next_turn = next((t for t in all_turns if t.parser_status == "unparsed"), None)
    if next_turn is None:
        raise HTTPException(
            status_code=422,
            detail="All turns have been processed. Use /analyze for a full snapshot.",
        )

    # 4. Parse the turn
    product_version = session.product_version or "unknown"

    try:
        event_bus.start_stage(trace.trace_id, "signal_extraction",
                              input_summary={"turn_sequence": next_turn.sequence_number})
    except Exception:  # noqa: BLE001
        pass

    parse_result = _get_dispatcher().dispatch(
        command=next_turn.raw_command,
        output=next_turn.raw_output,
        version=product_version,
    )

    # 5. Save signals to DB
    for sig in parse_result.signals:
        db_signal = Signal(
            turn_id=next_turn.id,
            signal_name=sig.signal_name,
            signal_value=sig.signal_value,
            value_type=sig.value_type,
            confidence=sig.confidence,
            extractor=sig.extractor,
            version_applicability=sig.version_applicability,
        )
        db.add(db_signal)

    # 6. Update turn parser status
    next_turn.parser_status = parse_result.status
    next_turn.parser_version = parse_result.parser_version
    if parse_result.parser_name:
        next_turn.canonical_command_family = parse_result.parser_name

    await db.commit()

    try:
        event_bus.complete_stage(trace.trace_id, "signal_extraction",
                                 output_summary={"signals_extracted": len(parse_result.signals),
                                                 "parser": parse_result.parser_name or "none"})
    except Exception:  # noqa: BLE001
        pass

    # 7. Fetch all signals up to and including this turn
    processed_turns = [t for t in all_turns if t.sequence_number <= next_turn.sequence_number]
    processed_turn_ids = [t.id for t in processed_turns]
    signals_result = await db.execute(
        select(Signal).where(Signal.turn_id.in_(processed_turn_ids))
    )
    all_signals = list(signals_result.scalars().all())

    # 8. Build state
    state = _build_state_from_db_signals(
        session_id=str(session_id),
        db_session=session,
        db_signals=all_signals,
        db_turns=processed_turns,
    )
    current_turn = next_turn.sequence_number

    # 9. Run reasoning engine
    try:
        result = await _get_engine().analyze(state=state, current_turn=current_turn, trace_id=trace.trace_id)
    except Exception as exc:
        logger.exception("step_session.engine_error", session_id=str(session_id), error=str(exc))
        try:
            event_bus.fail_stage(trace.trace_id, "response_assembly", str(exc))
        except Exception:  # noqa: BLE001
            pass
        raise HTTPException(status_code=500, detail=f"Reasoning engine error: {exc}") from exc

    event_bus.complete_trace(trace.trace_id)

    # 10. Save snapshot
    snapshot = await _save_snapshot(
        db=db,
        session_id=session_id,
        after_turn_id=next_turn.id,
        result=result,
    )

    return HypothesisSnapshotResponse.model_validate(snapshot)


@router.post("/{session_id}/replay", response_model=list[HypothesisSnapshotResponse])
async def replay_session(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Replay all turns sequentially.

    Processes each turn in sequence order: parse → signal extraction → analyze.
    Returns a snapshot after each turn. Useful for evaluation and benchmarking.
    """
    # 1. Fetch session
    session_result = await db.execute(select(Session).where(Session.id == session_id))
    session = session_result.scalar_one_or_none()
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found")

    # 2. Fetch all turns ordered by sequence
    turns_result = await db.execute(
        select(Turn)
        .where(Turn.session_id == session_id)
        .order_by(Turn.sequence_number)
    )
    all_turns = list(turns_result.scalars().all())

    if not all_turns:
        raise HTTPException(status_code=422, detail="Session has no turns to replay")

    product_version = session.product_version or "unknown"

    # Reset in-memory state for this session so replay starts fresh
    SessionStateManager.clear(str(session_id))

    snapshots: list[HypothesisSnapshot] = []
    accumulated_signals: list[Signal] = []
    processed_turns: list[Turn] = []

    for turn in all_turns:
        # Parse turn
        parse_result = _get_dispatcher().dispatch(
            command=turn.raw_command,
            output=turn.raw_output,
            version=product_version,
        )

        # Save signals for this turn
        for sig in parse_result.signals:
            db_signal = Signal(
                turn_id=turn.id,
                signal_name=sig.signal_name,
                signal_value=sig.signal_value,
                value_type=sig.value_type,
                confidence=sig.confidence,
                extractor=sig.extractor,
                version_applicability=sig.version_applicability,
            )
            db.add(db_signal)
            accumulated_signals.append(db_signal)

        # Update turn record
        turn.parser_status = parse_result.status
        turn.parser_version = parse_result.parser_version
        if parse_result.parser_name:
            turn.canonical_command_family = parse_result.parser_name

        await db.commit()
        processed_turns.append(turn)

        # Rebuild state up to this turn
        SessionStateManager.clear(str(session_id))
        state = _build_state_from_db_signals(
            session_id=str(session_id),
            db_session=session,
            db_signals=accumulated_signals,
            db_turns=processed_turns,
        )

        # Run reasoning engine
        try:
            result = await _get_engine().analyze(
                state=state,
                current_turn=turn.sequence_number,
            )
        except Exception as exc:
            logger.exception(
                "replay_session.engine_error",
                session_id=str(session_id),
                turn=turn.sequence_number,
                error=str(exc),
            )
            continue  # skip this turn's snapshot on failure

        snapshot = await _save_snapshot(
            db=db,
            session_id=session_id,
            after_turn_id=turn.id,
            result=result,
        )
        snapshots.append(snapshot)

    return [HypothesisSnapshotResponse.model_validate(s) for s in snapshots]


@router.get("/{session_id}/snapshots", response_model=list[HypothesisSnapshotResponse])
async def list_snapshots(
    session_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return all hypothesis snapshots for a session."""
    session_result = await db.execute(select(Session).where(Session.id == session_id))
    if session_result.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Session not found")

    result = await db.execute(
        select(HypothesisSnapshot)
        .where(HypothesisSnapshot.session_id == session_id)
        .order_by(HypothesisSnapshot.created_at)
    )
    snapshots = result.scalars().all()
    return [HypothesisSnapshotResponse.model_validate(s) for s in snapshots]


@router.get(
    "/{session_id}/snapshots/{snapshot_id}",
    response_model=HypothesisSnapshotResponse,
)
async def get_snapshot(
    session_id: uuid.UUID,
    snapshot_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Return a single hypothesis snapshot."""
    result = await db.execute(
        select(HypothesisSnapshot).where(
            HypothesisSnapshot.id == snapshot_id,
            HypothesisSnapshot.session_id == session_id,
        )
    )
    snapshot = result.scalar_one_or_none()
    if snapshot is None:
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return HypothesisSnapshotResponse.model_validate(snapshot)
