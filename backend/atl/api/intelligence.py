"""
Intelligence endpoints — adaptive, conversational input handling.

POST /api/v1/sessions/{id}/message
    Accepts any user input: transcript, log paste, natural language, or mixed.
    Returns: classification, extracted signals, analysis (if enough context), questions

POST /api/v1/sessions/{id}/answer
    User answers a clarification question (fills in a triage field).
    Returns: updated analysis and next questions

GET /api/v1/sessions/{id}/summary
    Returns what ATL currently knows about this session.
"""

from __future__ import annotations

import json
import time
import uuid
from typing import Any, AsyncGenerator, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from atl.auth import require_api_key
from atl.database import get_db
from atl.rate_limit import message_rate_limit
from atl.intelligence.context_manager import (
    ConversationContextManager,
    make_input_record,
)
from atl.intelligence.input_classifier import InputClassifier
from atl.intelligence.question_engine import QuestionEngine
from atl.intelligence.triage_extractor import TriageExtractor
from atl.log_analysis.iked_parser import IkedParser
from atl.log_analysis.log_detector import detect_log_type
from atl.models.session import Session
from atl.models.signal import Signal
from atl.models.turn import Turn
from atl.parsers.dispatcher import ParserDispatcher
from atl.state.session_state import SessionStateManager

logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/sessions",
    tags=["intelligence"],
    dependencies=[Depends(require_api_key)],
)

# Singletons
_classifier = InputClassifier()
_triage_extractor = TriageExtractor()
_question_engine = QuestionEngine()
_iked_parser = IkedParser()
_parser_dispatcher = ParserDispatcher()


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class MessageRequest(BaseModel):
    content: str
    source_hint: Optional[str] = None  # Optional type hint from the client


class AnswerRequest(BaseModel):
    field: str
    value: Any


class MessageResponse(BaseModel):
    input_classification: dict
    signals_extracted: list[dict]
    triage_updates: dict
    analysis: Optional[dict]
    questions: list[dict]
    state_summary: dict
    acknowledgment: str
    contradictions: list[dict] = []
    detected_issues: list[str] = []
    # Pipeline transparency (P10-F1C)
    is_degraded: bool = False
    degraded_reason: Optional[str] = None
    pipeline_stages: list[str] = []


class AnswerResponse(BaseModel):
    field_updated: str
    new_value: Any
    analysis: Optional[dict]
    questions: list[dict]
    state_summary: dict


class SummaryResponse(BaseModel):
    session_id: str
    known: dict
    missing: list[str]
    total_inputs: int
    total_signals: int
    can_produce_hypotheses: bool
    questions_asked: int


# ---------------------------------------------------------------------------
# Helper: ensure a DB session exists and persist signals as a synthetic turn
# ---------------------------------------------------------------------------

async def _persist_message_signals(
    db: AsyncSession,
    session_id: str,
    content_preview: str,
    content_type: str,
    signals: list[dict],
) -> Optional[uuid.UUID]:
    """
    Persist adaptive input signals to DB by creating a synthetic Turn row
    and linking Signal rows to it.

    If no DB session exists for session_id, creates a minimal 'chat' session.
    Returns the turn_id of the created synthetic turn, or None on failure.

    This ensures that signals gathered via /message are durable — they survive
    backend restarts and are available to /analyze for full reasoning.
    """
    try:
        # 1. Attempt to parse session_id as UUID
        try:
            session_uuid = uuid.UUID(session_id)
        except ValueError:
            # session_id is not a UUID — create a new session with this as case_id
            session_uuid = uuid.uuid4()

        # 2. Find or create the DB session
        result = await db.execute(select(Session).where(Session.id == session_uuid))
        db_session = result.scalar_one_or_none()

        if db_session is None:
            # Create a minimal 'chat' session — this covers the case where
            # /message is called without a prior /sessions POST.
            db_session = Session(
                id=session_uuid,
                source_type="chat",
                product_version="unknown",
                deployment_mode="unknown",
                scenario_type="site_to_site",
            )
            db.add(db_session)
            await db.flush()
            await db.refresh(db_session)
            logger.info(
                "intelligence.chat_session_created",
                session_id=str(session_uuid),
            )

        # 3. Determine the next sequence number for a synthetic turn
        count_result = await db.execute(
            select(func.count()).where(Turn.session_id == session_uuid)
        )
        existing_turn_count = count_result.scalar() or 0
        next_seq = existing_turn_count + 1

        # 4. Create the synthetic turn
        synthetic_turn = Turn(
            session_id=session_uuid,
            sequence_number=next_seq,
            replay_order=next_seq,
            device_role="unknown",
            raw_command=f"[adaptive_input:{content_type}]",
            raw_output=content_preview[:2000],  # truncated for storage
            canonical_command_family=f"adaptive_{content_type}",
            parser_status="parsed",
            parser_version="intelligence_v1",
        )
        db.add(synthetic_turn)
        await db.flush()
        await db.refresh(synthetic_turn)

        # 5. Persist each signal
        for sig in signals:
            db_signal = Signal(
                turn_id=synthetic_turn.id,
                signal_name=sig.get("signal_name", ""),
                signal_value=str(sig.get("signal_value", "")),
                value_type=sig.get("value_type", "string"),
                confidence=sig.get("confidence", "medium"),
                extractor=sig.get("extractor", "intelligence"),
            )
            db.add(db_signal)

        await db.commit()

        logger.info(
            "intelligence.signals_persisted",
            session_id=str(session_uuid),
            turn_id=str(synthetic_turn.id),
            signal_count=len(signals),
            content_type=content_type,
        )
        return synthetic_turn.id

    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "intelligence.persist_failed",
            session_id=session_id,
            error=str(exc),
        )
        try:
            await db.rollback()
        except Exception:  # noqa: BLE001
            pass
        return None


# ---------------------------------------------------------------------------
# Helper: run reasoning engine if we have enough context
# ---------------------------------------------------------------------------

async def _try_analyze(session_id: str, signals: list[dict]) -> Optional[dict]:
    """Attempt to run the reasoning engine with current signals."""
    try:
        from atl.reasoning.engine import ReasoningEngine

        state = SessionStateManager.get_or_create(session_id)
        state.update_from_signals(signals)
        engine = ReasoningEngine()
        result = await engine.analyze(state, current_turn=0)
        return result
    except Exception as exc:  # noqa: BLE001
        logger.warning("intelligence.analysis_failed", error=str(exc), session_id=session_id)
        return None


# ---------------------------------------------------------------------------
# Helper: build acknowledgment string
# ---------------------------------------------------------------------------

def _build_acknowledgment(
    classification: Any,
    signals: list[dict],
    triage_updates: dict,
    context_summary: dict,
    detected_issues: list[str] | None = None,
    content: str = "",
) -> str:
    ct = classification.content_type
    lt = classification.log_type

    parts: list[str] = []

    if ct == "log_file":
        log_desc = lt.replace("_", ".") if lt else "unknown log"
        parts.append(f"Received a {log_desc} log ({classification.line_count} lines).")
    elif ct == "transcript":
        parts.append(f"Received a terminal transcript ({classification.line_count} lines).")
    elif ct == "single_command_output":
        fam = classification.detected_command_family or "unknown command"
        parts.append(f"Received command output ({fam}).")
    elif ct == "natural_language":
        c_lower = content.lower() if hasattr(content, 'lower') else ""
        if any(w in c_lower for w in ["llm", "model", "provider", "anthropic", "google", "groq", "ollama", "openrouter"]):
            from atl.config import get_settings as _gs
            from atl.llm.provider_registry import get_registry as _gr
            try:
                _s = _gs()
                _reg = _gr()
                _active = getattr(_s, "active_provider", "unknown")
                _model = getattr(_s, "active_model", "unknown")
                _info = next((p for p in _reg.list_providers() if p.provider_id == _active), None)
                _display = _info.display_name if _info else _active
                parts.append(
                    f"I'm currently using {_display} ({_model}) as the active LLM provider. "
                    f"You can switch providers or check API key status using the \"LLM Providers\" button in the top navigation bar."
                )
            except Exception:
                parts.append("I'm a VPN diagnostic assistant. I use an LLM provider for analysis — configure one via the LLM Providers panel in the top nav.")
        elif any(w in c_lower for w in ["help", "what can you do", "how do i", "how do you", "what do you do"]):
            parts.append(
                "I'm ATL (AI Tech Lead) — a VPN diagnostic assistant for Check Point engineers. "
                "I can: (1) analyze iked.elg, vpnd.elg, ikev2trace, and terminal transcripts; "
                "(2) extract signals like peer IP, IKE version, error codes; "
                "(3) rank diagnostic hypotheses and suggest next commands. "
                "To get started, paste your log or command output in the text box."
            )
        elif any(w in c_lower for w in ["analyz", "diagnos", "what is", "why", "what's"]):
            parts.append(
                "To analyze your logs, paste them in the text box and press Send (or Enter). "
                "For a full hypothesis ranking, click ⚡ Analyze after sending your logs."
            )
        else:
            parts.append(
                "I'm a VPN diagnostic assistant. Paste your Check Point VPN logs (iked.elg, vpnd.elg, terminal transcripts) "
                "and I'll extract signals, identify issues, and suggest next troubleshooting steps."
            )
    elif ct == "mixed":
        parts.append("Received mixed content (log data + text).")
    else:
        content_check = content.lower() if hasattr(content, 'lower') else ""
        if any(p in content_check for p in ["analysis", "diagnose", "what", "why", "how", "?"]):
            parts.append(
                "To run analysis, click the ⚡ Analyze button below, "
                "or paste a log file / command output first."
            )
        else:
            parts.append("Received input. Paste a log or command output to extract signals.")

    if signals:
        high_conf = [s for s in signals if s.get("confidence") == "high" and s.get("signal_value") not in ("false", "0", "unknown")]
        parts.append(f"Extracted {len(signals)} signal(s){f' ({len(high_conf)} high-confidence)' if high_conf else ''}.")

    # Surface detected issues from log parsing (iked.elg)
    if detected_issues:
        for issue in detected_issues[:2]:  # max 2 issues in acknowledgment
            parts.append(f"Detected: {issue}")

    if triage_updates:
        fields = list(triage_updates.keys())
        parts.append(f"Updated triage fields: {', '.join(fields)}.")

    known_count = context_summary.get("triage_fields_known", 0)
    missing = context_summary.get("triage_fields_missing", [])
    if known_count:
        parts.append(f"Know {known_count} triage field(s).")
    if missing:
        parts.append(f"Still need: {', '.join(missing[:3])}{'...' if len(missing) > 3 else ''}.")

    return " ".join(parts)


# ---------------------------------------------------------------------------
# POST /api/v1/sessions/{session_id}/message
# ---------------------------------------------------------------------------

@router.post(
    "/{session_id}/message",
    response_model=MessageResponse,
    dependencies=[Depends(message_rate_limit)],
)
async def post_message(
    session_id: str,
    payload: MessageRequest,
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Accept any user input and process it adaptively.

    Returns classification, extracted signals, analysis (when possible), and
    the next 1-2 questions to ask.

    Signals extracted from log pastes and transcripts are persisted to the DB
    as a synthetic Turn + Signal rows, so they survive backend restarts and
    are available to /analyze for full reasoning.
    """
    content = payload.content
    if not content or not content.strip():
        raise HTTPException(status_code=400, detail="Content cannot be empty")

    # 1. Classify input
    classification = _classifier.classify(content)

    # 2. Extract triage fields (works on any content type)
    extracted_triage = _triage_extractor.extract(content)

    # 3. Extract signals based on content type
    signals: list[dict] = []
    analysis: Optional[dict] = None
    detected_issues: list[str] = []

    ct = classification.content_type
    lt = classification.log_type

    if ct == "log_file":
        # Re-run log type detection on content directly — classifier may have
        # scored too conservatively when the content lacks exact iked.elg headers
        # (e.g., raw grep output that contains NO_PROPOSAL_CHOSEN but not the
        # "process_packet1phase1:" markers).
        effective_lt = lt if lt and lt != "unknown_log" else detect_log_type(content)

        if effective_lt == "iked_elg":
            summary = _iked_parser.parse(content)
            signals = summary.signals
            detected_issues = summary.detected_issues
            logger.info(
                "iked_log_parsed",
                session_id=session_id,
                peers=list(summary.peers.keys()),
                issues=detected_issues,
                signal_count=len(signals),
            )
        else:
            # Generic log: use dispatcher with a synthetic command.
            # Use "cat log.elg" so the IkeDebugLogParser registry pattern
            # (r"cat.*\.(elg|log)") can match and extract IKE signals.
            result = _parser_dispatcher.dispatch(
                command="cat log.elg", output=content
            )
            signals = [
                {
                    "signal_name": s.signal_name,
                    "signal_value": s.signal_value,
                    "value_type": s.value_type,
                    "confidence": s.confidence,
                    "extractor": s.extractor,
                }
                for s in result.signals
            ]

    elif ct == "transcript":
        # Run the ingestion pipeline for transcripts
        try:
            from atl.ingestion.session_builder import SessionBuilder
            builder = SessionBuilder()
            built = builder.build(content)
            # Collect signals by running dispatcher over each turn
            state = SessionStateManager.get_or_create(session_id)
            for turn in built.turns:
                parse_result = _parser_dispatcher.dispatch(
                    command=turn.raw_command,
                    output=turn.raw_output,
                    version=built.product_version,
                )
                for s in parse_result.signals:
                    signals.append({
                        "signal_name": s.signal_name,
                        "signal_value": s.signal_value,
                        "value_type": s.value_type,
                        "confidence": s.confidence,
                        "extractor": s.extractor,
                    })
        except Exception as exc:  # noqa: BLE001
            logger.warning("transcript_parse_failed", error=str(exc))

    elif ct == "single_command_output":
        # Infer command family and dispatch
        family = classification.detected_command_family or ""
        inferred_cmd = family.replace("_", " ")
        result = _parser_dispatcher.dispatch(
            command=inferred_cmd, output=content
        )
        signals = [
            {
                "signal_name": s.signal_name,
                "signal_value": s.signal_value,
                "value_type": s.value_type,
                "confidence": s.confidence,
                "extractor": s.extractor,
            }
            for s in result.signals
        ]

    # 4. Persist signals to DB (creates synthetic Turn + Signal rows for durability)
    if signals:
        await _persist_message_signals(
            db=db,
            session_id=session_id,
            content_preview=content,
            content_type=ct,
            signals=signals,
        )

    # 5. Get or create conversation context
    ctx = ConversationContextManager.get_or_create(session_id)

    # 6. Update triage fields from extraction
    triage_source = "extracted_from_log" if ct == "log_file" else "extracted_from_transcript" if ct == "transcript" else "inferred"
    triage_updates_raw = ctx.update_from_triage_extraction(extracted_triage, source=triage_source)

    # Also apply extractable fields from classifier
    clf_field_updates = ctx.update_from_triage_extraction(
        classification.extractable_triage_fields, source="inferred"
    )
    triage_updates_raw.update(clf_field_updates)

    # Convert triage updates to serializable dict
    triage_updates_dict = {
        name: {
            "value": tf.value,
            "confidence": tf.confidence,
            "source": tf.source,
        }
        for name, tf in triage_updates_raw.items()
    }

    # 7. Add input record to context
    input_record = make_input_record(
        raw_content=content[:500],  # truncate for storage
        classification=classification,
        signals_extracted=signals,
        triage_updates=triage_updates_raw,
    )
    ctx.add_input_record(input_record)

    # 8. Try analysis if we have enough context
    _ANALYSIS_REQUEST_PHRASES = [
        "what's your analysis", "whats your analysis", "what is your analysis",
        "analyze", "analyse", "diagnose", "give me your", "tell me what",
        "what do you think", "what's wrong", "whats wrong", "what is wrong",
        "run analysis", "show me", "your thoughts", "any ideas", "hypothesis",
        "what could be", "any findings",
    ]
    content_lower = content.lower()
    is_explicit_analysis_request = any(
        phrase in content_lower for phrase in _ANALYSIS_REQUEST_PHRASES
    )

    has_triage_context = len([f for f in ctx.triage_fields.values() if f.value is not None]) >= 2
    should_analyze = (
        (is_explicit_analysis_request and has_triage_context)
        or (ctx.can_produce_hypotheses and signals)
    )

    if should_analyze:
        state = SessionStateManager.get_or_create(session_id)
        state.update_from_signals(signals)
        # Sync triage context to session state (needed for triage-only and log-based analysis)
        known = ctx.what_do_we_know()
        if known.get("issue_mode"):
            state.triage.issue_mode = known["issue_mode"]["value"]
        if known.get("peer_ip"):
            state.triage.peer_ip = known["peer_ip"]["value"]
        if known.get("ike_version"):
            state.triage.ike_version = known["ike_version"]["value"]
        if known.get("product_version"):
            state.environment.product_version = known["product_version"]["value"]
            state.environment.environment_confidence = "high"
        if known.get("deployment_mode"):
            state.environment.deployment_mode = known["deployment_mode"]["value"]
        if known.get("was_working_before") is not None:
            state.triage.was_working_before = known["was_working_before"]["value"]

        analysis = await _try_analyze(session_id, signals)

    # 9. Generate next questions
    all_signals_dict = ctx.all_signals()
    next_questions = _question_engine.next_questions(
        known_fields=ctx.known_as_dict(),
        signals=all_signals_dict,
        max_questions=2,
    )
    for q in next_questions:
        ctx.add_question_asked(q)

    # 10. Build summary
    ctx_summary = ctx.get_summary()

    # 11. Build acknowledgment
    ack = _build_acknowledgment(classification, signals, triage_updates_dict, ctx_summary, detected_issues, content=content)

    # 12. Extract contradictions from analysis (if available) or from session state
    contradictions: list[dict] = []
    if analysis and "contradictions" in analysis:
        contradictions = analysis["contradictions"]
    elif signals:
        # Run contradiction detection directly when analysis wasn't triggered
        from atl.state.contradiction_detector import ContradictionDetector
        _detector = ContradictionDetector()
        state_for_check = SessionStateManager.get_or_create(session_id)
        raw_contradictions = _detector.detect(state_for_check)
        contradictions = [
            {
                "signal_a": c.signal_a_name,
                "value_a": c.signal_a_value,
                "signal_b": c.signal_b_name,
                "value_b": c.signal_b_value,
                "description": c.description,
            }
            for c in raw_contradictions
        ]

    # Build pipeline transparency fields
    _is_degraded = bool(analysis and analysis.get("_degraded"))
    _degraded_reason: Optional[str] = (analysis.get("_degraded_reason") if analysis else None)
    # Always populate pipeline stages — classify/extract/triage always run
    _pipeline_stages = ["classify", "extract", "triage"]
    if should_analyze:
        _pipeline_stages += ["prerank", "gap_analysis", "llm_synthesis", "policy_validation"]

    return MessageResponse(
        input_classification={
            "content_type": classification.content_type,
            "log_type": classification.log_type,
            "detected_command_family": classification.detected_command_family,
            "detected_version": classification.detected_version,
            "detected_peer_ip": classification.detected_peer_ip,
            "confidence": classification.confidence,
            "line_count": classification.line_count,
            "notes": classification.classification_notes,
        },
        signals_extracted=signals,
        triage_updates=triage_updates_dict,
        analysis=analysis,
        questions=next_questions,
        state_summary=ctx_summary,
        acknowledgment=ack,
        contradictions=contradictions,
        detected_issues=detected_issues,
        is_degraded=_is_degraded,
        degraded_reason=_degraded_reason,
        pipeline_stages=_pipeline_stages,
    )


# ---------------------------------------------------------------------------
# POST /api/v1/sessions/{session_id}/answer
# ---------------------------------------------------------------------------

@router.post("/{session_id}/answer", response_model=AnswerResponse)
async def post_answer(session_id: str, payload: AnswerRequest) -> Any:
    """
    Accept a user's answer to a clarification question.
    Updates the triage field and returns updated analysis + next questions.
    """
    ctx = ConversationContextManager.get_or_create(session_id)

    # Parse the answer to canonical form
    canonical_value = _question_engine.parse_answer(payload.field, str(payload.value))

    # Update context
    ctx.update_from_user_answer(payload.field, canonical_value)

    # Sync to session state
    state = SessionStateManager.get_or_create(session_id)
    known = ctx.what_do_we_know()
    if "issue_mode" in known:
        state.triage.issue_mode = known["issue_mode"]["value"]
    if "peer_ip" in known:
        state.triage.peer_ip = known["peer_ip"]["value"]
    if "ike_version" in known:
        state.triage.ike_version = known["ike_version"]["value"]
    if "product_version" in known:
        state.environment.product_version = known["product_version"]["value"]
    if "deployment_mode" in known:
        state.environment.deployment_mode = known["deployment_mode"]["value"]
    if "was_working_before" in known:
        state.triage.was_working_before = known["was_working_before"]["value"]

    analysis: Optional[dict] = None
    if ctx.can_produce_hypotheses:
        try:
            from atl.reasoning.engine import ReasoningEngine
            state = SessionStateManager.get_or_create(session_id)

            # Sync ALL known triage fields to session state
            known = ctx.what_do_we_know()
            if known.get("issue_mode"):
                state.triage.issue_mode = known["issue_mode"]["value"]
            if known.get("peer_ip"):
                state.triage.peer_ip = known["peer_ip"]["value"]
            if known.get("ike_version"):
                state.triage.ike_version = known["ike_version"]["value"]
            if known.get("product_version"):
                state.environment.product_version = known["product_version"]["value"]
                state.environment.environment_confidence = "high"
            if known.get("deployment_mode"):
                state.environment.deployment_mode = known["deployment_mode"]["value"]
            if known.get("was_working_before") is not None:
                state.triage.was_working_before = known["was_working_before"]["value"]

            # Also add any accumulated signals from previous inputs
            all_sig_dicts = [
                {"signal_name": k, "signal_value": v, "value_type": "string",
                 "confidence": "medium", "extractor": "context_manager"}
                for k, v in ctx.all_signals().items()
            ]
            if all_sig_dicts:
                state.update_from_signals(all_sig_dicts)

            engine = ReasoningEngine()
            analysis = await engine.analyze(state, current_turn=len(ctx.inputs_received))
        except Exception as exc:
            logger.warning("intelligence.answer_analysis_failed", error=str(exc), session_id=session_id)
            analysis = None

    # Next questions
    next_questions = _question_engine.next_questions(
        known_fields=ctx.known_as_dict(),
        signals=ctx.all_signals(),
        max_questions=2,
    )
    for q in next_questions:
        ctx.add_question_asked(q)

    return AnswerResponse(
        field_updated=payload.field,
        new_value=canonical_value,
        analysis=analysis,
        questions=next_questions,
        state_summary=ctx.get_summary(),
    )


# ---------------------------------------------------------------------------
# GET /api/v1/sessions/{session_id}/summary
# ---------------------------------------------------------------------------

@router.get("/{session_id}/summary", response_model=SummaryResponse)
async def get_summary(session_id: str) -> Any:
    """Return what ATL currently knows about this conversation session."""
    ctx = ConversationContextManager.get(session_id)
    if ctx is None:
        # No conversation started yet — return empty
        return SummaryResponse(
            session_id=session_id,
            known={},
            missing=[
                "issue_mode", "peer_ip", "was_working_before",
                "product_version", "ike_version", "deployment_mode", "change_observed"
            ],
            total_inputs=0,
            total_signals=0,
            can_produce_hypotheses=False,
            questions_asked=0,
        )

    s = ctx.get_summary()
    return SummaryResponse(
        session_id=session_id,
        known=ctx.what_do_we_know(),
        missing=ctx.what_is_missing(),
        total_inputs=s["inputs_received"],
        total_signals=s["total_signals"],
        can_produce_hypotheses=ctx.can_produce_hypotheses,
        questions_asked=s["questions_asked"],
    )


# ---------------------------------------------------------------------------
# POST /api/v1/sessions/{session_id}/message/stream  — SSE streaming endpoint
# ---------------------------------------------------------------------------

def _sse_event(event_type: str, data: dict) -> str:
    """Format a single Server-Sent Event."""
    return f"event: {event_type}\ndata: {json.dumps(data, default=str)}\n\n"


@router.post(
    "/{session_id}/message/stream",
    dependencies=[Depends(message_rate_limit)],
)
async def stream_message(
    session_id: str,
    payload: MessageRequest,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Process message with real-time SSE stage-by-stage updates."""
    content = payload.content
    if not content or not content.strip():
        raise HTTPException(status_code=400, detail="Content cannot be empty")

    async def generate() -> AsyncGenerator[str, None]:
        _pipeline_start = time.perf_counter()

        # ── Stage 1: Classification ──────────────────────────────────
        t0 = time.perf_counter()
        yield _sse_event("stage_start", {
            "stage": "classify",
            "label": "Input Classification",
            "input_summary": f"Raw input: {len(content)} chars, {content.count(chr(10))+1} lines",
            "input_preview": content[:200] + ("…" if len(content) > 200 else ""),
        })

        classification = _classifier.classify(content)
        ct = classification.content_type
        lt = classification.log_type

        yield _sse_event("stage_complete", {
            "stage": "classify",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"Classified as {ct}" + (f" ({lt})" if lt and lt != "unknown_log" else "") + f" — confidence {classification.confidence}",
            "output": {
                "content_type": ct,
                "log_type": lt,
                "confidence": classification.confidence,
                "line_count": classification.line_count,
                "notes": classification.classification_notes,
                "detected_version": classification.detected_version,
                "detected_peer_ip": classification.detected_peer_ip,
                "detected_command_family": classification.detected_command_family,
            }
        })

        # ── Stage 2: Triage Extraction ───────────────────────────────
        t0 = time.perf_counter()
        yield _sse_event("stage_start", {
            "stage": "triage",
            "label": "Triage Field Extraction",
            "input_summary": f"Scanning {ct} content for triage fields (peer IP, IKE version, product version, etc.)",
        })

        extracted_triage = _triage_extractor.extract(content)

        _triage_fields_found = list(extracted_triage.keys()) if isinstance(extracted_triage, dict) else []
        yield _sse_event("stage_complete", {
            "stage": "triage",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": (f"Extracted {len(_triage_fields_found)} triage fields: {', '.join(_triage_fields_found[:5])}" if _triage_fields_found else "No triage fields found in this input"),
            "output": {
                "fields_found": _triage_fields_found,
                "field_values": {k: str(v)[:80] for k, v in (extracted_triage.items() if isinstance(extracted_triage, dict) else [])},
            }
        })

        # ── Stage 3: Signal Extraction ───────────────────────────────
        t0 = time.perf_counter()
        yield _sse_event("stage_start", {
            "stage": "signals",
            "label": "Signal Extraction",
            "input_summary": f"Parsing {ct}/{lt or 'auto-detect'} with specialized extractors",
        })

        signals: list[dict] = []
        detected_issues: list[str] = []

        if ct == "log_file":
            effective_lt = lt if lt and lt != "unknown_log" else detect_log_type(content)
            if effective_lt == "iked_elg":
                iked_result = _iked_parser.parse(content)
                signals = iked_result.signals
                detected_issues = iked_result.detected_issues
            else:
                result = _parser_dispatcher.dispatch(command="cat log.elg", output=content)
                signals = [
                    {"signal_name": s.signal_name, "signal_value": s.signal_value,
                     "value_type": s.value_type, "confidence": s.confidence, "extractor": s.extractor}
                    for s in result.signals
                ]

        elif ct == "transcript":
            try:
                from atl.ingestion.session_builder import SessionBuilder
                builder = SessionBuilder()
                built = builder.build(content)
                for turn in built.turns:
                    parse_result = _parser_dispatcher.dispatch(
                        command=turn.raw_command, output=turn.raw_output,
                        version=built.product_version,
                    )
                    for s in parse_result.signals:
                        signals.append({
                            "signal_name": s.signal_name, "signal_value": s.signal_value,
                            "value_type": s.value_type, "confidence": s.confidence, "extractor": s.extractor,
                        })
            except Exception as exc:  # noqa: BLE001
                logger.warning("stream.transcript_parse_failed", error=str(exc))

        elif ct == "single_command_output":
            family = classification.detected_command_family or ""
            inferred_cmd = family.replace("_", " ")
            result = _parser_dispatcher.dispatch(command=inferred_cmd, output=content)
            signals = [
                {"signal_name": s.signal_name, "signal_value": s.signal_value,
                 "value_type": s.value_type, "confidence": s.confidence, "extractor": s.extractor}
                for s in result.signals
            ]

        # Emit each signal individually for real-time display
        for sig in signals:
            yield _sse_event("signal_found", sig)

        _top_signals = [s.get("signal_name", "?") for s in signals[:5]]
        yield _sse_event("stage_complete", {
            "stage": "signals",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"Extracted {len(signals)} signals" + (f": {', '.join(_top_signals)}" if _top_signals else "") + (f" — {len(detected_issues)} issues detected" if detected_issues else ""),
            "output": {
                "signal_count": len(signals),
                "detected_issues": detected_issues,
                "top_signals": [{"name": s.get("signal_name"), "value": str(s.get("signal_value", ""))[:60]} for s in signals[:8]],
            }
        })

        # ── Stage 4: Persist to DB ───────────────────────────────────
        t0 = time.perf_counter()
        yield _sse_event("stage_start", {
            "stage": "persist",
            "label": "Persistence to Database",
            "input_summary": f"{len(signals)} signals to persist for session {session_id[:8]}…",
        })

        turn_id = None
        if signals:
            turn_id = await _persist_message_signals(
                db=db, session_id=session_id,
                content_preview=content, content_type=ct, signals=signals,
            )

        yield _sse_event("stage_complete", {
            "stage": "persist",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"{'Saved' if turn_id else 'Skipped (no signals)'} — {len(signals)} signals" + (f" as turn {turn_id}" if turn_id else ""),
            "output": {"saved": turn_id is not None, "turn_id": str(turn_id) if turn_id else None, "signal_count": len(signals)}
        })

        # ── Stage 5: Context Update ──────────────────────────────────
        t0 = time.perf_counter()
        yield _sse_event("stage_start", {
            "stage": "context",
            "label": "Session Context Update",
            "input_summary": f"Merging {len(signals)} signals + triage data into session context",
        })

        ctx = ConversationContextManager.get_or_create(session_id)
        triage_source = (
            "extracted_from_log" if ct == "log_file"
            else "extracted_from_transcript" if ct == "transcript"
            else "inferred"
        )
        triage_updates_raw = ctx.update_from_triage_extraction(extracted_triage, source=triage_source)
        clf_field_updates = ctx.update_from_triage_extraction(
            classification.extractable_triage_fields, source="inferred"
        )
        triage_updates_raw.update(clf_field_updates)
        triage_updates_dict = {
            name: {"value": tf.value, "confidence": tf.confidence, "source": tf.source}
            for name, tf in triage_updates_raw.items()
        }
        input_record = make_input_record(
            raw_content=content[:500], classification=classification,
            signals_extracted=signals, triage_updates=triage_updates_raw,
        )
        ctx.add_input_record(input_record)
        ctx_summary = ctx.get_summary()
        known_count = len([f for f in ctx.triage_fields.values() if f.value is not None])

        yield _sse_event("stage_complete", {
            "stage": "context",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"{known_count} triage fields known — {'ready for analysis' if ctx.can_produce_hypotheses else 'need more evidence'}",
            "output": {
                "triage_fields_known": known_count,
                "triage_updates": list(triage_updates_dict.keys()),
                "fields_detail": {name: {"value": d["value"], "confidence": d["confidence"]} for name, d in triage_updates_dict.items()},
                "can_produce_hypotheses": ctx.can_produce_hypotheses,
            }
        })

        # ── Stage 6: Analysis Decision ───────────────────────────────
        t0 = time.perf_counter()
        yield _sse_event("stage_start", {
            "stage": "decision",
            "label": "Analysis Decision",
            "input_summary": f"Evaluating: {len(signals)} signals, {known_count} triage fields, explicit_request=checking…",
        })

        _ANALYSIS_PHRASES = [
            "what's your analysis", "whats your analysis", "what is your analysis",
            "analyze", "analyse", "diagnose", "give me your", "tell me what",
            "what do you think", "what's wrong", "whats wrong", "what is wrong",
            "run analysis", "show me", "your thoughts", "any ideas", "hypothesis",
            "what could be", "any findings",
        ]
        content_lower = content.lower()
        is_explicit = any(p in content_lower for p in _ANALYSIS_PHRASES)
        has_triage = known_count >= 2
        should_analyze = (is_explicit and has_triage) or (ctx.can_produce_hypotheses and bool(signals))

        yield _sse_event("stage_complete", {
            "stage": "decision",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": ("✓ Proceeding to reasoning engine" if should_analyze else "✗ Not enough evidence yet") + f" — {len(signals)} signals, {known_count} triage fields",
            "output": {
                "should_analyze": should_analyze,
                "reason": (
                    "Sufficient signals and triage context" if should_analyze
                    else "Need more evidence — paste logs or answer the questions"
                ),
                "signal_count": len(signals),
                "triage_fields_known": known_count,
                "explicit_request": is_explicit,
            }
        })

        # ── Stages 7-11: Reasoning Engine (when should_analyze=True) ─
        analysis: Optional[dict] = None
        if should_analyze:
            from atl.reasoning.engine import ReasoningEngine

            state = SessionStateManager.get_or_create(session_id)
            state.update_from_signals(signals)
            known = ctx.what_do_we_know()
            if known.get("issue_mode"):
                state.triage.issue_mode = known["issue_mode"]["value"]
            if known.get("peer_ip"):
                state.triage.peer_ip = known["peer_ip"]["value"]
            if known.get("ike_version"):
                state.triage.ike_version = known["ike_version"]["value"]
            if known.get("product_version"):
                state.environment.product_version = known["product_version"]["value"]
                state.environment.environment_confidence = "high"
            if known.get("deployment_mode"):
                state.environment.deployment_mode = known["deployment_mode"]["value"]
            if known.get("was_working_before") is not None:
                state.triage.was_working_before = known["was_working_before"]["value"]

            engine = ReasoningEngine()
            _stage_labels = {
                "contradiction_detection": "Checking for Contradictions",
                "knowledge_matching": "Matching Against Knowledge Base",
                "gap_analysis": "Finding Evidence Gaps",
                "llm_synthesis": "AI Reasoning (LLM Synthesis)",
                "policy_validation": "Validating Output Safety",
            }

            async for step in engine.analyze_stepwise(state, current_turn=0):
                stage_name = step["stage"]
                status = step["status"]

                if stage_name == "final_result":
                    analysis = step["output"]
                    continue

                if status == "start":
                    yield _sse_event("stage_start", {
                        "stage": stage_name,
                        "label": _stage_labels.get(stage_name, stage_name),
                        "input_summary": step.get("input_summary"),
                    })
                else:
                    yield _sse_event("stage_complete", {
                        "stage": stage_name,
                        "status": status,
                        "duration_ms": step.get("duration_ms", 0),
                        "output": step.get("output", {}),
                        "summary": step.get("summary"),
                    })

        # ── Stage 12: Question Generation ────────────────────────────
        t0 = time.perf_counter()
        _use_llm_questions = should_analyze and analysis is not None
        yield _sse_event("stage_start", {
            "stage": "questions",
            "label": "Question Generation",
            "input_summary": f"Generating {'context-aware' if _use_llm_questions else 'follow-up'} questions via {'LLM' if _use_llm_questions else 'deterministic engine'} ({known_count} known fields, {len(signals)} signals)",
        })

        all_signals_dict = ctx.all_signals()
        try:
            if _use_llm_questions:
                hyp_list = analysis.get("hypotheses", []) if analysis else []  # type: ignore[union-attr]
                next_questions = await _question_engine.next_questions_llm(
                    known_fields=ctx.known_as_dict(),
                    signals=all_signals_dict,
                    hypotheses=hyp_list,
                    max_questions=2,
                )
            else:
                next_questions = _question_engine.next_questions(
                    known_fields=ctx.known_as_dict(), signals=all_signals_dict, max_questions=2,
                )
        except Exception as _qe:  # noqa: BLE001
            logger.warning("stream.question_gen_failed", error=str(_qe))
            next_questions = _question_engine.next_questions(
                known_fields=ctx.known_as_dict(), signals=all_signals_dict, max_questions=2,
            )

        for q in next_questions:
            ctx.add_question_asked(q)

        _q_text = next_questions[0].get("question", "") if next_questions else ""
        yield _sse_event("stage_complete", {
            "stage": "questions",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"{len(next_questions)} follow-up question{'s' if len(next_questions) != 1 else ''} generated" + (f": \"{_q_text[:60]}…\"" if _q_text else ""),
            "output": {
                "question_count": len(next_questions),
                "questions": [{"text": q.get("question", "?"), "field": q.get("field", "?")} for q in next_questions[:3]],
                "source": "llm" if _use_llm_questions else "deterministic",
            }
        })

        # ── Contradictions ───────────────────────────────────────────
        contradictions: list[dict] = []
        if analysis and "contradictions" in analysis:
            contradictions = analysis["contradictions"]
        elif signals:
            from atl.state.contradiction_detector import ContradictionDetector
            _det = ContradictionDetector()
            state_check = SessionStateManager.get_or_create(session_id)
            raw = _det.detect(state_check)
            contradictions = [
                {"signal_a": c.signal_a_name, "value_a": c.signal_a_value,
                 "signal_b": c.signal_b_name, "value_b": c.signal_b_value,
                 "description": c.description}
                for c in raw
            ]

        # ── Acknowledgment ───────────────────────────────────────────
        ack = _build_acknowledgment(
            classification, signals, triage_updates_dict, ctx_summary, detected_issues, content=content
        )

        _is_degraded = bool(analysis and analysis.get("_degraded"))
        _degraded_reason: Optional[str] = analysis.get("_degraded_reason") if analysis else None
        _pipeline_stages = ["classify", "triage", "signals", "persist", "context", "decision"]
        if should_analyze:
            _pipeline_stages += ["contradiction_detection", "knowledge_matching", "gap_analysis", "llm_synthesis", "policy_validation"]
        _pipeline_stages += ["questions"]

        # ── Final pipeline_complete event ────────────────────────────
        _total_ms = round((time.perf_counter() - _pipeline_start) * 1000, 2)
        yield _sse_event("pipeline_complete", {
            "total_duration_ms": _total_ms,
            "response": {
                "input_classification": {
                    "content_type": ct, "log_type": lt,
                    "detected_command_family": classification.detected_command_family,
                    "detected_version": classification.detected_version,
                    "detected_peer_ip": classification.detected_peer_ip,
                    "confidence": classification.confidence,
                    "line_count": classification.line_count,
                    "notes": classification.classification_notes,
                },
                "signals_extracted": signals,
                "triage_updates": triage_updates_dict,
                "analysis": analysis,
                "questions": next_questions,
                "state_summary": ctx_summary,
                "acknowledgment": ack,
                "contradictions": contradictions,
                "detected_issues": detected_issues,
                "is_degraded": _is_degraded,
                "degraded_reason": _degraded_reason,
                "pipeline_stages": _pipeline_stages,
            }
        })

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
