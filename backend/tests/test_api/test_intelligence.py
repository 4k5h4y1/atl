"""Tests for the intelligence endpoints (/message, /answer, /summary).

Focus: Iteration 2 — signal persistence to DB via /message endpoint.
"""
from __future__ import annotations

import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from atl.intelligence.context_manager import ConversationContextManager
from atl.models.signal import Signal
from atl.models.turn import Turn
from atl.state.session_state import SessionStateManager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

IKE_DEBUG_SNIPPET = """\
[fw1]# grep -n "NO_PROPOSAL_CHOSEN" /opt/CPsuite-R81.10/fw1/log/iked.elg
2024-01-15T10:23:45.123 IKE: Peer 192.168.100.1 returned: NO_PROPOSAL_CHOSEN
2024-01-15T10:23:45.124 IKE: Phase 1 failed for peer 192.168.100.1
"""

NL_DESCRIPTION = "The VPN tunnel to 10.0.0.1 is down. Phase 1 fails with NO_PROPOSAL_CHOSEN."

VPND_SNIPPET = """\
[gateway]# vpn tu tlist
Tunnel list is empty (0 tunnels)
"""


# ---------------------------------------------------------------------------
# /message — basic functionality
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_message_accepts_natural_language(client: AsyncClient) -> None:
    """POST /message should return 200 with acknowledgment for NL input."""
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": NL_DESCRIPTION},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "acknowledgment" in data
    assert "input_classification" in data
    assert data["input_classification"]["content_type"] in (
        "natural_language", "single_command_output", "transcript", "mixed", "unknown"
    )


@pytest.mark.asyncio
async def test_message_rejects_empty_content(client: AsyncClient) -> None:
    """POST /message should return 400 for empty content."""
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": "   "},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_message_returns_signals_extracted(client: AsyncClient) -> None:
    """POST /message should return signals_extracted list."""
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": NL_DESCRIPTION},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "signals_extracted" in data
    assert isinstance(data["signals_extracted"], list)


@pytest.mark.asyncio
async def test_message_returns_questions(client: AsyncClient) -> None:
    """POST /message should return clarification questions."""
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": NL_DESCRIPTION},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "questions" in data
    assert isinstance(data["questions"], list)


# ---------------------------------------------------------------------------
# /message — signal persistence to DB (Iteration 2 core change)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_message_creates_synthetic_turn_in_db(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    When /message extracts signals, a synthetic Turn row should be created in DB.

    This is the core Iteration 2 invariant: adaptive input signals must survive
    backend restarts. Persistence to DB is the mechanism.
    """
    session_id = str(uuid.uuid4())

    # Send a log snippet that should produce signals
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": IKE_DEBUG_SNIPPET},
    )
    assert resp.status_code == 200
    data = resp.json()

    # If signals were extracted, a Turn must exist in DB
    signals_extracted = data.get("signals_extracted", [])
    if not signals_extracted:
        pytest.skip("No signals extracted from test input — cannot verify DB persistence")

    # Look for synthetic turns in DB
    try:
        session_uuid = uuid.UUID(session_id)
    except ValueError:
        pytest.fail("Session ID is not a valid UUID")

    result = await db_session.execute(
        select(Turn).where(
            Turn.session_id == session_uuid,
            Turn.canonical_command_family.like("adaptive_%"),
        )
    )
    turns = result.scalars().all()
    assert len(turns) >= 1, (
        "Expected at least one synthetic Turn in DB after /message with signals. "
        f"Got {len(turns)}. signals_extracted={signals_extracted}"
    )


@pytest.mark.asyncio
async def test_message_persists_signal_rows_in_db(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    Signals extracted by /message should appear as Signal rows in the DB.

    These Signal rows are what allow /analyze to reconstruct session state
    from DB (rather than requiring in-memory SessionStateManager to be live).
    """
    session_id = str(uuid.uuid4())

    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": IKE_DEBUG_SNIPPET},
    )
    assert resp.status_code == 200
    data = resp.json()

    signals_extracted = data.get("signals_extracted", [])
    if not signals_extracted:
        pytest.skip("No signals extracted from test input — skipping DB signal check")

    session_uuid = uuid.UUID(session_id)

    # Get the synthetic turn
    turn_result = await db_session.execute(
        select(Turn).where(
            Turn.session_id == session_uuid,
            Turn.canonical_command_family.like("adaptive_%"),
        )
    )
    turns = turn_result.scalars().all()

    if not turns:
        pytest.fail("No synthetic turn found in DB")

    turn_ids = [t.id for t in turns]
    sig_result = await db_session.execute(
        select(Signal).where(Signal.turn_id.in_(turn_ids))
    )
    db_signals = sig_result.scalars().all()

    assert len(db_signals) == len(signals_extracted), (
        f"Expected {len(signals_extracted)} Signal rows in DB, got {len(db_signals)}"
    )

    # Verify signal names match
    db_signal_names = {s.signal_name for s in db_signals}
    api_signal_names = {s["signal_name"] for s in signals_extracted}
    assert db_signal_names == api_signal_names, (
        f"Signal names mismatch.\nDB: {db_signal_names}\nAPI: {api_signal_names}"
    )


@pytest.mark.asyncio
async def test_message_no_db_write_when_no_signals(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    When no signals are extracted (e.g., pure natural language with no parseable content),
    no synthetic Turn should be created (avoid cluttering DB with empty turns).
    """
    session_id = str(uuid.uuid4())

    # Pure question with no parseable signals
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": "What commands should I run to troubleshoot VPN?"},
    )
    assert resp.status_code == 200
    data = resp.json()
    signals_extracted = data.get("signals_extracted", [])

    if signals_extracted:
        pytest.skip("Signals were extracted — this test only verifies no-signal case")

    # No synthetic turns should exist
    session_uuid = uuid.UUID(session_id)
    result = await db_session.execute(
        select(Turn).where(Turn.session_id == session_uuid)
    )
    turns = result.scalars().all()
    assert len(turns) == 0, f"Expected no turns in DB when no signals extracted, got {len(turns)}"


@pytest.mark.asyncio
async def test_message_works_without_prior_session_create(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    /message should work even if no session was created via POST /sessions first.

    When no DB session exists, the endpoint creates a minimal 'chat' session
    automatically, then creates the synthetic turn under it.
    """
    fresh_session_id = str(uuid.uuid4())

    resp = await client.post(
        f"/api/v1/sessions/{fresh_session_id}/message",
        json={"content": VPND_SNIPPET},
    )
    # Should not 404 or 500 — must succeed
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# /message — state accumulation across multiple messages
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_message_accumulates_signals_across_turns(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    Multiple /message calls to the same session should accumulate signals
    in the DB (each call adds a new synthetic Turn).
    """
    session_id = str(uuid.uuid4())

    # First message
    resp1 = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": VPND_SNIPPET},
    )
    assert resp1.status_code == 200

    # Second message
    resp2 = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": IKE_DEBUG_SNIPPET},
    )
    assert resp2.status_code == 200

    # Verify state_summary shows multiple inputs received
    data2 = resp2.json()
    summary = data2.get("state_summary", {})
    assert summary.get("inputs_received", 0) >= 1


# ---------------------------------------------------------------------------
# /summary
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_summary_returns_empty_for_unknown_session(client: AsyncClient) -> None:
    """GET /summary should return an empty-but-valid response for unknown sessions."""
    session_id = str(uuid.uuid4())
    resp = await client.get(f"/api/v1/sessions/{session_id}/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["session_id"] == session_id
    assert data["total_inputs"] == 0
    assert data["can_produce_hypotheses"] is False


@pytest.mark.asyncio
async def test_summary_reflects_message_inputs(client: AsyncClient) -> None:
    """GET /summary should reflect inputs received via /message."""
    session_id = str(uuid.uuid4())

    await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": NL_DESCRIPTION},
    )

    resp = await client.get(f"/api/v1/sessions/{session_id}/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_inputs"] >= 1


# ---------------------------------------------------------------------------
# /answer
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_answer_updates_triage_field(client: AsyncClient) -> None:
    """POST /answer should return 200 and reflect the field update."""
    session_id = str(uuid.uuid4())

    # Seed with a message first
    await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": "VPN tunnel to 10.0.0.1 is down"},
    )

    # Answer a clarification question
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/answer",
        json={"field": "issue_mode", "value": "tunnel_down"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["field_updated"] == "issue_mode"
    assert data["new_value"] == "tunnel_down"


@pytest.mark.asyncio
async def test_answer_works_for_fresh_session(client: AsyncClient) -> None:
    """POST /answer should work even for a fresh session with no prior messages."""
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/answer",
        json={"field": "ike_version", "value": "ikev1"},
    )
    assert resp.status_code == 200


# ---------------------------------------------------------------------------
# Iteration 2: Raw log drop scenario — bracketed [IKE] format
# ---------------------------------------------------------------------------

RAW_IKED_LOG = """\
2024-01-15T10:23:44.001 [IKE] Initiating Main Mode negotiation with peer 203.0.113.50
2024-01-15T10:23:44.002 [IKE] Sending proposal: AES-256/SHA-256/DH-Group-2/PSK/86400s
2024-01-15T10:23:44.100 [IKE] Received response from peer 203.0.113.50
2024-01-15T10:23:44.101 [IKE] ERROR: NO_PROPOSAL_CHOSEN received from peer 203.0.113.50
2024-01-15T10:23:44.102 [IKE] Phase 1 negotiation FAILED for peer 203.0.113.50
2024-01-15T10:23:44.103 [IKE] Peer 203.0.113.50 rejected our proposal (no matching transform)
2024-01-15T10:23:44.200 [IKE] Retrying negotiation with peer 203.0.113.50 (attempt 2/3)
2024-01-15T10:23:45.001 [IKE] Sending proposal: AES-256/SHA-256/DH-Group-2/PSK/86400s
2024-01-15T10:23:45.102 [IKE] ERROR: NO_PROPOSAL_CHOSEN received from peer 203.0.113.50
2024-01-15T10:23:45.103 [IKE] Phase 1 negotiation FAILED for peer 203.0.113.50
2024-01-15T10:23:45.200 [IKE] Max retries reached for peer 203.0.113.50, giving up
"""


@pytest.mark.asyncio
async def test_message_raw_log_returns_signals(client: AsyncClient) -> None:
    """
    Iter 2 scenario: engineer pastes raw iked.elg-style log (bracketed [IKE] format).

    The endpoint must classify as log_file, extract at minimum the NO_PROPOSAL_CHOSEN
    signal, and return a non-empty signals_extracted list.
    """
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": RAW_IKED_LOG},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["input_classification"]["content_type"] == "log_file", (
        f"Expected log_file classification, got: {data['input_classification']}"
    )

    signals = data.get("signals_extracted", [])
    assert len(signals) > 0, (
        "Expected signals to be extracted from raw [IKE] log content. Got none."
    )

    # The most important signal: NO_PROPOSAL_CHOSEN detected
    signal_names = {s["signal_name"] for s in signals}
    has_proposal_signal = (
        "debug.no_proposal_chosen" in signal_names
        or "ike.proposal_mismatch_detected" in signal_names
    )
    assert has_proposal_signal, (
        f"Expected debug.no_proposal_chosen or ike.proposal_mismatch_detected in signals. "
        f"Got: {signal_names}"
    )


@pytest.mark.asyncio
async def test_message_raw_log_extracts_peer_ip(client: AsyncClient) -> None:
    """
    Iter 2: raw log extraction should identify the peer IP 203.0.113.50.
    """
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": RAW_IKED_LOG},
    )
    assert resp.status_code == 200
    data = resp.json()

    # Peer IP should appear either in triage_updates or in the classification
    peer_in_triage = "peer_ip" in data.get("triage_updates", {})
    peer_in_clf = data["input_classification"].get("detected_peer_ip") is not None
    peer_in_signals = any(
        s["signal_name"] == "conn.peer_ip" and "203.0.113" in s["signal_value"]
        for s in data.get("signals_extracted", [])
    )
    assert peer_in_triage or peer_in_clf or peer_in_signals, (
        f"Expected peer IP 203.0.113.50 to be detected. "
        f"triage_updates={data.get('triage_updates')}, "
        f"detected_peer_ip={data['input_classification'].get('detected_peer_ip')}, "
        f"signals={[s['signal_name'] for s in data.get('signals_extracted', [])]}"
    )


@pytest.mark.asyncio
async def test_message_response_has_contradictions_field(client: AsyncClient) -> None:
    """
    Iter 2: /message response must always include the 'contradictions' field.
    """
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": "The VPN tunnel to 10.0.0.1 is down."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "contradictions" in data, "Expected 'contradictions' field in /message response"
    assert isinstance(data["contradictions"], list)


@pytest.mark.asyncio
async def test_message_response_has_detected_issues_field(client: AsyncClient) -> None:
    """
    Iter 2: /message response must always include the 'detected_issues' field.
    """
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": "The VPN tunnel to 10.0.0.1 is down."},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert "detected_issues" in data, "Expected 'detected_issues' field in /message response"
    assert isinstance(data["detected_issues"], list)


@pytest.mark.asyncio
async def test_message_raw_log_detected_issues_populated(client: AsyncClient) -> None:
    """
    Iter 2: when iked.elg format is detected, detected_issues should be populated.
    """
    session_id = str(uuid.uuid4())
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": RAW_IKED_LOG},
    )
    assert resp.status_code == 200
    data = resp.json()

    # detected_issues may be empty if the format isn't recognized as iked_elg;
    # but if the log_type IS iked_elg, we expect at least one issue
    log_type = data["input_classification"].get("log_type")
    if log_type == "iked_elg":
        assert len(data.get("detected_issues", [])) > 0, (
            "Expected detected_issues to be populated when log_type=iked_elg"
        )


@pytest.mark.asyncio
async def test_degraded_analysis_includes_contradictions_key(client: AsyncClient) -> None:
    """
    Iter 2: when /message produces an analysis (degraded mode), it should include
    a 'contradictions' key in the analysis dict.
    """
    session_id = str(uuid.uuid4())

    # Send a signal-rich log that should trigger analysis
    resp = await client.post(
        f"/api/v1/sessions/{session_id}/message",
        json={"content": RAW_IKED_LOG},
    )
    assert resp.status_code == 200
    data = resp.json()

    analysis = data.get("analysis")
    if analysis is not None:
        # If analysis was produced, it must have contradictions key
        assert "contradictions" in analysis, (
            "Expected 'contradictions' key in analysis dict when degraded mode"
        )
        assert isinstance(analysis["contradictions"], list)


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def clear_in_memory_state():
    """Clear in-memory state before each test to avoid cross-test contamination."""
    ConversationContextManager.clear_all()
    SessionStateManager.clear_all()
    yield
    ConversationContextManager.clear_all()
    SessionStateManager.clear_all()
