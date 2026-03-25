"""
API endpoint tests using HTTPX AsyncClient against the live FastAPI app.
"""

import pytest
from httpx import AsyncClient, ASGITransport
from atl.main import app

CRL_LOG = """[iked0 3856]@fz401bcc[22 Jun, 10:10:05][LDAP] ldap_search_ext_s: Can't contact LDAP server (-1)
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] get_crl: download CRL from ldap://crl.example.com failed
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] Certificate verify error, depth 1 for certificate with subject '/CN=SubCA1'
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] Certificate verify error for peer 10.10.70.50"""


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c


class TestHealthEndpoint:
    pytestmark = pytest.mark.asyncio

    @pytest.mark.asyncio
    async def test_health_returns_ok(self, client: AsyncClient):
        response = await client.get("/api/v1/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


class TestProviderEndpoints:
    pytestmark = pytest.mark.asyncio

    @pytest.mark.asyncio
    async def test_get_providers_returns_list(self, client: AsyncClient):
        response = await client.get("/api/v1/providers")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1, f"Expected at least 1 provider, got {len(data)}"

    @pytest.mark.asyncio
    async def test_get_providers_has_required_fields(self, client: AsyncClient):
        response = await client.get("/api/v1/providers")
        assert response.status_code == 200
        providers = response.json()
        required_fields = {"provider_id", "display_name", "status", "is_active"}
        for provider in providers:
            for field in required_fields:
                assert field in provider, (
                    f"Provider missing required field '{field}': {provider}"
                )

    @pytest.mark.asyncio
    async def test_switch_provider_valid(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/providers/active",
            json={"provider_id": "groq", "model": "llama-3.3-70b-versatile"},
        )
        assert response.status_code == 200

    @pytest.mark.asyncio
    async def test_switch_provider_invalid(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/providers/active",
            json={"provider_id": "nonexistent_xyz", "model": "m"},
        )
        assert response.status_code in (400, 422), (
            f"Expected 400 or 422 for invalid provider, got {response.status_code}"
        )

    @pytest.mark.asyncio
    async def test_provider_health_all(self, client: AsyncClient):
        response = await client.get("/api/v1/providers/health")
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, dict)
        assert len(data) >= 1, f"Expected at least 1 provider in health response, got {data}"

    @pytest.mark.asyncio
    async def test_provider_health_single(self, client: AsyncClient):
        response = await client.get("/api/v1/providers/google/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data, f"Expected 'status' key in response, got {data}"


class TestModuleEndpoints:
    pytestmark = pytest.mark.asyncio

    @pytest.mark.asyncio
    async def test_get_modules_returns_11(self, client: AsyncClient):
        response = await client.get("/api/v1/modules")
        assert response.status_code == 200
        data = response.json()
        assert len(data) == 11, f"Expected 11 modules, got {len(data)}"

    @pytest.mark.asyncio
    async def test_get_modules_has_required_fields(self, client: AsyncClient):
        response = await client.get("/api/v1/modules")
        assert response.status_code == 200
        modules = response.json()
        required_fields = {"module_id", "display_name", "category", "enabled"}
        for module in modules:
            for field in required_fields:
                assert field in module, (
                    f"Module missing required field '{field}': {module}"
                )

    @pytest.mark.asyncio
    async def test_toggle_module_disable(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/modules/preranker/toggle",
            json={"enabled": False},
        )
        assert response.status_code == 200
        assert response.json()["enabled"] is False

    @pytest.mark.asyncio
    async def test_toggle_module_enable(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/modules/preranker/toggle",
            json={"enabled": True},
        )
        assert response.status_code == 200
        assert response.json()["enabled"] is True

    @pytest.mark.asyncio
    async def test_toggle_required_module_fails(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/modules/output_validator/toggle",
            json={"enabled": False},
        )
        assert response.status_code == 400, (
            f"Expected 400 when disabling a required module, got {response.status_code}"
        )

    @pytest.mark.asyncio
    async def test_get_pipeline_order(self, client: AsyncClient):
        response = await client.get("/api/v1/modules/pipeline-order")
        assert response.status_code == 200
        data = response.json()
        assert "pipeline_order" in data, f"Expected 'pipeline_order' key, got {data}"
        assert len(data["pipeline_order"]) > 0

    @pytest.mark.asyncio
    async def test_get_presets(self, client: AsyncClient):
        response = await client.get("/api/v1/modules/presets")
        assert response.status_code == 200
        data = response.json()
        assert "presets" in data, f"Expected 'presets' key, got {data}"
        assert len(data["presets"]) >= 3, (
            f"Expected at least 3 presets, got {len(data['presets'])}"
        )

    @pytest.mark.asyncio
    async def test_apply_preset_parse_only(self, client: AsyncClient):
        response = await client.post("/api/v1/modules/presets/parse_only/apply")
        assert response.status_code == 200
        data = response.json()
        assert "enabled_modules" in data, (
            f"Expected 'enabled_modules' key in response, got {data}"
        )

    @pytest.mark.asyncio
    async def test_run_pipeline(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/modules/run",
            json={"input": CRL_LOG, "session_id": "test"},
        )
        assert response.status_code == 200
        data = response.json()
        assert "stage_timings" in data, (
            f"Expected 'stage_timings' key in response, got {list(data.keys())}"
        )
        assert "total_duration_ms" in data, (
            f"Expected 'total_duration_ms' key in response, got {list(data.keys())}"
        )


class TestSelfCheckEndpoints:
    pytestmark = pytest.mark.asyncio

    @pytest.mark.asyncio
    async def test_quick_self_check_returns_report(self, client: AsyncClient):
        response = await client.get("/api/v1/self-check/quick")
        assert response.status_code == 200
        data = response.json()
        for key in ("overall_status", "checks", "summary", "quick_fixes"):
            assert key in data, f"Expected '{key}' key in self-check response, got {list(data.keys())}"

    @pytest.mark.asyncio
    async def test_quick_self_check_overall_status_valid(self, client: AsyncClient):
        response = await client.get("/api/v1/self-check/quick")
        assert response.status_code == 200
        overall_status = response.json()["overall_status"]
        assert overall_status in ("healthy", "degraded", "broken"), (
            f"Unexpected overall_status: '{overall_status}'"
        )

    @pytest.mark.asyncio
    async def test_self_check_checks_have_required_fields(self, client: AsyncClient):
        response = await client.get("/api/v1/self-check/quick")
        assert response.status_code == 200
        checks = response.json()["checks"]
        required_fields = {"check_id", "category", "name", "status", "message", "severity"}
        for check in checks:
            for field in required_fields:
                assert field in check, (
                    f"Check missing required field '{field}': {check}"
                )
