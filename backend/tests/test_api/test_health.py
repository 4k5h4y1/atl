"""Tests for the health endpoint and basic session listing."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_returns_200(client: AsyncClient) -> None:
    """GET /health should return 200 with the expected body."""
    response = await client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "atl"


@pytest.mark.asyncio
async def test_list_sessions_returns_200(client: AsyncClient) -> None:
    """GET /api/v1/sessions should return 200 with a list (may contain prior test data)."""
    response = await client.get("/api/v1/sessions")
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body, list)


@pytest.mark.asyncio
async def test_create_session_returns_201(client: AsyncClient) -> None:
    """POST /api/v1/sessions should create a new session and return 201."""
    payload = {
        "source_type": "paste",
        "product_version": "R81.20",
        "deployment_mode": "standalone",
        "scenario_type": "site_to_site",
        "transcript_text": "expert\n[Expert@gw]# vpn tu\n",
    }
    response = await client.post("/api/v1/sessions", json=payload)
    assert response.status_code == 201
    body = response.json()
    assert body["source_type"] == "paste"
    assert body["product_version"] == "R81.20"
    assert "id" in body


@pytest.mark.asyncio
async def test_get_session_returns_404_for_unknown_id(client: AsyncClient) -> None:
    """GET /api/v1/sessions/{id} with an unknown UUID should return 404."""
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await client.get(f"/api/v1/sessions/{fake_id}")
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_analyze_returns_200(client: AsyncClient) -> None:
    """POST /api/v1/sessions/{id}/analyze should return 200 with a hypothesis snapshot."""
    payload = {
        "source_type": "paste",
        "product_version": "R81.10",
        "deployment_mode": "distributed",
        "scenario_type": "site_to_site",
        "transcript_text": "some output",
    }
    create_resp = await client.post("/api/v1/sessions", json=payload)
    assert create_resp.status_code == 201
    session_id = create_resp.json()["id"]

    # /analyze is fully implemented. Any session with content produces at least
    # one turn (via the raw_log_input fallback) and returns a snapshot.
    response = await client.post(f"/api/v1/sessions/{session_id}/analyze")
    assert response.status_code == 200
    data = response.json()
    assert "ranked_hypotheses" in data
