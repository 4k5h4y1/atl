"""
Integration tests for the analysis API endpoints.

Tests:
  - test_analyze_missing_session_returns_404
  - test_analyze_empty_session_returns_422
  - test_step_processes_first_turn (create a session with a turn, call /step, verify snapshot)
  - test_snapshot_includes_contradictions_field
  - test_list_snapshots_empty_for_new_session
"""
from __future__ import annotations

import uuid
import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from atl.models.session import Session
from atl.models.turn import Turn
from atl.state.session_state import SessionStateManager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

VPN_TLIST_OUTPUT = """\
**********     Tunnels Information Start     **********

No tunnels found for peer 10.1.1.1

**********     Tunnels Information End     **********
"""

IKE_SA_TABLE_OUTPUT = """\
HOST            NAME                         ID     #VALS  #PEAK  #SLINKS
localhost       IKE_SA_table                 8171     0       2      0
"""

NO_PROPOSAL_OUTPUT = """\
2024-03-15 10:23:45 IKE: peer 10.1.1.1: Phase 1 - Received notification: NO_PROPOSAL_CHOSEN
2024-03-15 10:24:15 IKE: peer 10.1.1.1: Phase 1 - Received notification: NO_PROPOSAL_CHOSEN
"""


async def _create_session_with_turns(
    db_session: AsyncSession,
    session_id: uuid.UUID,
    turns: list[dict],
) -> None:
    """Create a DB session and add turns to it."""
    db_s = Session(
        id=session_id,
        source_type="transcript",
        product_version="R81.10",
        deployment_mode="standalone",
        scenario_type="site_to_site",
        issue_mode="tunnel_down",
        ike_version="ikev1",
    )
    db_session.add(db_s)
    await db_session.flush()

    for i, turn_data in enumerate(turns, 1):
        db_turn = Turn(
            session_id=session_id,
            sequence_number=i,
            replay_order=i,
            device_role="gateway",
            raw_command=turn_data["command"],
            raw_output=turn_data["output"],
            parser_status="unparsed",
        )
        db_session.add(db_turn)

    await db_session.commit()


# ---------------------------------------------------------------------------
# /analyze tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_analyze_missing_session_returns_404(client: AsyncClient) -> None:
    """POST /analyze on a non-existent session must return 404."""
    missing_id = str(uuid.uuid4())
    resp = await client.post(f"/api/v1/sessions/{missing_id}/analyze")
    assert resp.status_code == 404
    data = resp.json()
    assert "not found" in data["detail"].lower()


@pytest.mark.asyncio
async def test_analyze_empty_session_returns_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """POST /analyze on a session with no turns must return 422."""
    session_id = uuid.uuid4()
    db_s = Session(
        id=session_id,
        source_type="transcript",
        product_version="R81.10",
        deployment_mode="standalone",
        scenario_type="site_to_site",
    )
    db_session.add(db_s)
    await db_session.commit()

    resp = await client.post(f"/api/v1/sessions/{session_id}/analyze")
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_step_processes_first_turn(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    POST /step should parse the first unparsed turn, run reasoning,
    and return a HypothesisSnapshot with the required fields.
    """
    session_id = uuid.uuid4()
    await _create_session_with_turns(
        db_session=db_session,
        session_id=session_id,
        turns=[
            {"command": "vpn tu tlist", "output": VPN_TLIST_OUTPUT},
            {"command": "fw tab -t IKE_SA_table -s", "output": IKE_SA_TABLE_OUTPUT},
        ],
    )

    resp = await client.post(f"/api/v1/sessions/{session_id}/step")
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"

    data = resp.json()

    # Snapshot must have all required fields
    assert "id" in data
    assert "session_id" in data
    assert data["session_id"] == str(session_id)
    assert "ranked_hypotheses" in data
    assert isinstance(data["ranked_hypotheses"], list)
    assert "response_confidence" in data
    assert data["response_confidence"] in ("high", "medium", "low")
    assert "contradictions" in data
    assert isinstance(data["contradictions"], list)
    assert "reasoning_trace" in data


@pytest.mark.asyncio
async def test_snapshot_includes_contradictions_field(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """
    Iteration 2: HypothesisSnapshot returned by /analyze must include
    a 'contradictions' field (even if empty).
    """
    session_id = uuid.uuid4()
    await _create_session_with_turns(
        db_session=db_session,
        session_id=session_id,
        turns=[
            {
                "command": "grep -i NO_PROPOSAL $FWDIR/log/iked.elg",
                "output": NO_PROPOSAL_OUTPUT,
            },
        ],
    )

    # First step to parse the turn
    step_resp = await client.post(f"/api/v1/sessions/{session_id}/step")
    assert step_resp.status_code == 200, f"step failed: {step_resp.text}"

    # Now run full analyze
    analyze_resp = await client.post(f"/api/v1/sessions/{session_id}/analyze")
    assert analyze_resp.status_code == 200, f"analyze failed: {analyze_resp.text}"

    data = analyze_resp.json()
    assert "contradictions" in data, (
        "HypothesisSnapshotResponse must include 'contradictions' field"
    )
    assert isinstance(data["contradictions"], list)


@pytest.mark.asyncio
async def test_list_snapshots_empty_for_new_session(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """GET /snapshots should return an empty list for a new session with no analysis yet."""
    session_id = uuid.uuid4()
    db_s = Session(
        id=session_id,
        source_type="transcript",
        product_version="R81.10",
        deployment_mode="standalone",
        scenario_type="site_to_site",
    )
    db_session.add(db_s)
    await db_session.commit()

    resp = await client.get(f"/api/v1/sessions/{session_id}/snapshots")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 0


@pytest.mark.asyncio
async def test_step_missing_session_returns_404(client: AsyncClient) -> None:
    """POST /step on a non-existent session must return 404."""
    missing_id = str(uuid.uuid4())
    resp = await client.post(f"/api/v1/sessions/{missing_id}/step")
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_step_all_turns_processed_returns_422(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """POST /step when all turns already parsed should return 422."""
    session_id = uuid.uuid4()
    db_s = Session(
        id=session_id,
        source_type="transcript",
        product_version="R81.10",
        deployment_mode="standalone",
        scenario_type="site_to_site",
    )
    db_session.add(db_s)
    await db_session.flush()

    # Create a turn that's already parsed
    db_turn = Turn(
        session_id=session_id,
        sequence_number=1,
        replay_order=1,
        device_role="gateway",
        raw_command="vpn tu tlist",
        raw_output=VPN_TLIST_OUTPUT,
        parser_status="parsed",
    )
    db_session.add(db_turn)
    await db_session.commit()

    resp = await client.post(f"/api/v1/sessions/{session_id}/step")
    assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def clear_in_memory_state():
    """Clear in-memory state before each test to avoid cross-test contamination."""
    SessionStateManager.clear_all()
    yield
    SessionStateManager.clear_all()
