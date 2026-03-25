"""
Pipeline integration tests — verify the full module pipeline runs end-to-end.
"""

import pytest
from atl.modules.pipeline_runner import PipelineRunner, PipelineRunResult, DirectLLMResult
from atl.modules.registry import get_module_registry, reset_module_registry
from atl.config import get_settings

CRL_LOG = """[iked0 3856]@fz401bcc[22 Jun, 10:10:05][LDAP] ldap_search_ext_s: Can't contact LDAP server (-1)
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] get_crl: download CRL from ldap://crl.example.com failed
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] Certificate verify error, depth 1 for certificate with subject '/CN=SubCA1'
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] Certificate verify error for peer 10.10.70.50"""


@pytest.fixture(autouse=True)
def fresh_registry():
    reset_module_registry()
    yield
    reset_module_registry()


class TestFullPipeline:
    pytestmark = pytest.mark.asyncio

    @pytest.mark.asyncio
    async def test_full_pipeline_crl_log(self):
        registry = get_module_registry()
        runner = PipelineRunner(registry)
        result = await runner.run(raw_input=CRL_LOG, session_context={})
        assert isinstance(result, PipelineRunResult)
        assert result.total_duration_ms > 0
        assert "log_detector" in result.module_results
        assert "parser_dispatcher" in result.module_results

    @pytest.mark.asyncio
    async def test_pipeline_all_modules_reported(self):
        registry = get_module_registry()
        runner = PipelineRunner(registry)
        result = await runner.run(raw_input=CRL_LOG, session_context={})
        expected_modules = {
            "log_detector",
            "input_classifier",
            "triage_extractor",
            "segmenter",
            "metadata_extractor",
            "parser_dispatcher",
            "preranker",
            "evidence_gap",
            "llm_synthesizer",
            "output_validator",
            "question_engine",
        }
        for module_id in expected_modules:
            assert module_id in result.module_results, (
                f"Module '{module_id}' not found in module_results"
            )

    @pytest.mark.asyncio
    async def test_pipeline_trace_callback(self):
        registry = get_module_registry()
        runner = PipelineRunner(registry)
        callbacks = []

        async def trace_callback(module_id: str, status: str, metadata=None):
            callbacks.append((module_id, status))

        await runner.run(
            raw_input=CRL_LOG,
            session_context={},
            trace_callback=trace_callback,
        )
        assert len(callbacks) >= 5, (
            f"Expected at least 5 trace callbacks, got {len(callbacks)}"
        )

    @pytest.mark.asyncio
    async def test_pipeline_parse_only_preset(self):
        registry = get_module_registry()
        registry.apply_preset("parse_only")
        runner = PipelineRunner(registry)
        result = await runner.run(raw_input=CRL_LOG, session_context={})
        assert "llm_synthesizer" in result.module_results
        llm_status = result.module_results["llm_synthesizer"].status
        assert llm_status == "skipped", (
            f"Expected llm_synthesizer to be 'skipped', got '{llm_status}'"
        )

    @pytest.mark.asyncio
    async def test_pipeline_degraded_when_no_llm(self):
        registry = get_module_registry()
        # Point active provider to a nonexistent one
        try:
            registry.set_active("nonexistent_provider_xyz", "nonexistent-model")
        except Exception:
            pass
        runner = PipelineRunner(registry)
        result = await runner.run(raw_input=CRL_LOG, session_context={})
        llm_error = result.module_results.get("llm_synthesizer")
        assert result.is_degraded or (
            llm_error is not None and llm_error.status in ("error", "skipped")
        ), "Expected pipeline to be degraded or llm_synthesizer to error/skip when no LLM provider is available"

    @pytest.mark.asyncio
    async def test_pipeline_survives_module_error(self, monkeypatch):
        registry = get_module_registry()

        # Monkeypatch the log_detector module's run method to raise
        log_detector = registry.get_module("log_detector")
        async def boom(*args, **kwargs):
            raise RuntimeError("Injected test error")

        monkeypatch.setattr(log_detector, "execute", boom)

        runner = PipelineRunner(registry)
        # Should not raise
        result = await runner.run(raw_input=CRL_LOG, session_context={})

        # Other modules should still have run
        ran_modules = [
            mid
            for mid, mr in result.module_results.items()
            if mr.status in ("success", "skipped", "error")
        ]
        assert len(ran_modules) > 1, (
            "Expected other modules to still run after one module error"
        )


class TestDirectToLLM:
    pytestmark = pytest.mark.asyncio

    @pytest.mark.asyncio
    async def test_direct_to_llm_returns_result(self):
        settings = get_settings()
        has_provider = any([
            settings.groq_api_key,
            settings.google_api_key,
            settings.anthropic_api_key,
            settings.openrouter_api_key,
        ])
        if not has_provider:
            pytest.skip("No LLM provider API key configured")

        registry = get_module_registry()
        runner = PipelineRunner(registry)
        result = await runner.run_direct_to_llm(raw_input=CRL_LOG)
        assert isinstance(result, DirectLLMResult)
        if result.is_degraded:
            pytest.skip("All configured LLM providers unreachable — skipping content assertions")
        assert result.text and len(result.text) > 0, "Expected non-empty text from LLM"
        assert result.provider and len(result.provider) > 0, "Expected non-empty provider"

    @pytest.mark.asyncio
    async def test_direct_to_llm_degraded_without_llm(self):
        registry = get_module_registry()
        try:
            registry.set_active("nonexistent_provider_xyz", "nonexistent-model")
        except Exception:
            pass
        runner = PipelineRunner(registry)
        # Should return a degraded result, not raise
        result = await runner.run_direct_to_llm(raw_input=CRL_LOG)
        assert isinstance(result, DirectLLMResult)
        assert result.is_degraded is True, (
            "Expected is_degraded=True when no valid LLM provider is configured"
        )
