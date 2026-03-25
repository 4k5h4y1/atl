"""
Tests for the ATL module registry, individual module execution, presets, and pipeline runner.
Run from backend/ directory: pytest tests/test_modules.py
"""

import pytest

from atl.modules.registry import get_module_registry, reset_module_registry
from atl.modules.base import ModuleInfo, ModuleResult

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EXPECTED_MODULE_IDS = [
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
]

CRL_LOG = """\
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][LDAP] ldap_search_ext_s: Can't contact LDAP server (-1)
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] get_crl: download CRL from ldap://... failed
[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] Certificate verify error, depth 1"""

VALID_STATUSES = {"success", "error", "skipped", "bypassed"}


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=False)
def clean_registry():
    """Reset the module registry before and after each test that needs isolation."""
    reset_module_registry()
    yield get_module_registry()
    reset_module_registry()


# ---------------------------------------------------------------------------
# TestModuleRegistry
# ---------------------------------------------------------------------------

class TestModuleRegistry:

    def test_all_modules_registered(self, clean_registry):
        modules = clean_registry.list_modules()
        assert len(modules) == 11, (
            f"Expected 11 modules, got {len(modules)}. "
            f"Registered: {[m.module_id for m in modules]}"
        )
        registered_ids = {m.module_id for m in modules}
        for expected_id in EXPECTED_MODULE_IDS:
            assert expected_id in registered_ids, (
                f"Module '{expected_id}' not found in registry. "
                f"Registered IDs: {registered_ids}"
            )

    def test_module_info_complete(self, clean_registry):
        modules = clean_registry.list_modules()
        for m in modules:
            assert isinstance(m, ModuleInfo), (
                f"Module entry is not ModuleInfo: {type(m)}"
            )
            assert m.module_id and len(m.module_id) > 0, (
                f"module_id is empty: {m}"
            )
            assert m.display_name and len(m.display_name) > 0, (
                f"display_name is empty for module_id='{m.module_id}'"
            )
            assert m.category is not None, (
                f"category is None for module_id='{m.module_id}'"
            )
            assert isinstance(m.enabled, bool), (
                f"'enabled' must be bool for module_id='{m.module_id}', got {type(m.enabled)}"
            )
            assert isinstance(m.is_required, bool), (
                f"'is_required' must be bool for module_id='{m.module_id}', got {type(m.is_required)}"
            )

    def test_required_module_cannot_disable(self, clean_registry):
        with pytest.raises(ValueError):
            clean_registry.toggle("output_validator", False)

    def test_toggle_module_roundtrip(self, clean_registry):
        # Disable
        clean_registry.toggle("preranker", False)
        assert clean_registry.is_enabled("preranker") is False, (
            "preranker should be disabled after toggle(False)"
        )
        # Re-enable
        clean_registry.toggle("preranker", True)
        assert clean_registry.is_enabled("preranker") is True, (
            "preranker should be enabled after toggle(True)"
        )

    def test_pipeline_order_contains_all(self, clean_registry):
        order = clean_registry.get_pipeline_order()
        for module_id in EXPECTED_MODULE_IDS:
            assert module_id in order, (
                f"'{module_id}' missing from pipeline order. Order: {order}"
            )

    def test_pipeline_order_is_list_of_strings(self, clean_registry):
        order = clean_registry.get_pipeline_order()
        assert isinstance(order, list), (
            f"get_pipeline_order() must return a list, got {type(order)}"
        )
        for item in order:
            assert isinstance(item, str), (
                f"Pipeline order item must be str, got {type(item)}: {item!r}"
            )


# ---------------------------------------------------------------------------
# TestModuleExecution
# ---------------------------------------------------------------------------

def _assert_module_result(result, expected_module_id: str):
    assert isinstance(result, ModuleResult), (
        f"execute() for '{expected_module_id}' must return ModuleResult, got {type(result)}"
    )
    assert result.module_id == expected_module_id, (
        f"result.module_id='{result.module_id}' does not match expected '{expected_module_id}'"
    )
    assert result.status in VALID_STATUSES, (
        f"result.status='{result.status}' for '{expected_module_id}' not in {VALID_STATUSES}"
    )


class TestModuleExecution:

    @pytest.mark.asyncio
    async def test_log_detector_execute(self, clean_registry):
        module = clean_registry.get_module("log_detector")
        context = {"raw_input": "[iked0 123 456]@hostname[22 Jun, 10:10:05][IKE] test message", "session_id": "test"}
        result = await module.execute({}, context)
        _assert_module_result(result, "log_detector")

    @pytest.mark.asyncio
    async def test_input_classifier_execute(self, clean_registry):
        module = clean_registry.get_module("input_classifier")
        context = {"raw_input": "[iked0 123 456]@hostname[22 Jun, 10:10:05][IKE] test message", "session_id": "test"}
        result = await module.execute({}, context)
        _assert_module_result(result, "input_classifier")

    @pytest.mark.asyncio
    async def test_triage_extractor_execute(self, clean_registry):
        module = clean_registry.get_module("triage_extractor")
        context = {"raw_input": "[iked0 3856]@fz401bcc[22 Jun, 10:10:05][IKE] peer ip: 10.10.70.50 connection failed", "session_id": "test"}
        result = await module.execute({}, context)
        _assert_module_result(result, "triage_extractor")

    @pytest.mark.asyncio
    async def test_segmenter_execute(self, clean_registry):
        module = clean_registry.get_module("segmenter")
        context = {"raw_input": "[Expert@hostname]# show version\nProduct version: R81.20\n[Expert@hostname]# fw ctl pstat\noutput here", "session_id": "test"}
        result = await module.execute({}, context)
        _assert_module_result(result, "segmenter")

    @pytest.mark.asyncio
    async def test_metadata_extractor_execute(self, clean_registry):
        module = clean_registry.get_module("metadata_extractor")
        context = {"raw_input": "Product version: R81.20 build 631\nOS: Gaia R81.20", "session_id": "test"}
        result = await module.execute({}, context)
        _assert_module_result(result, "metadata_extractor")

    @pytest.mark.asyncio
    async def test_parser_dispatcher_execute(self, clean_registry):
        module = clean_registry.get_module("parser_dispatcher")
        context = {"raw_input": "fw ctl pstat\n output data here", "session_id": "test"}
        result = await module.execute({}, context)
        _assert_module_result(result, "parser_dispatcher")

    @pytest.mark.asyncio
    async def test_preranker_execute(self, clean_registry):
        module = clean_registry.get_module("preranker")
        prior = {"parser_dispatcher": ModuleResult(module_id="parser_dispatcher", status="success",
                  data={"signals": []}, duration_ms=10.0, error=None, metadata={})}
        result = await module.execute(prior, {"raw_input": "", "session_id": "test"})
        _assert_module_result(result, "preranker")

    @pytest.mark.asyncio
    async def test_evidence_gap_execute(self, clean_registry):
        module = clean_registry.get_module("evidence_gap")
        prior = {"parser_dispatcher": ModuleResult(module_id="parser_dispatcher", status="success",
                  data={"signals": []}, duration_ms=5.0, error=None, metadata={})}
        result = await module.execute(prior, {"raw_input": "", "session_id": "test"})
        _assert_module_result(result, "evidence_gap")

    @pytest.mark.asyncio
    async def test_output_validator_execute(self, clean_registry):
        module = clean_registry.get_module("output_validator")
        prior = {"llm_synthesizer": ModuleResult(module_id="llm_synthesizer", status="success",
                  data={"answer": "CRL failure.", "confidence": 0.9}, duration_ms=200.0, error=None, metadata={})}
        result = await module.execute(prior, {"raw_input": CRL_LOG, "session_id": "test"})
        _assert_module_result(result, "output_validator")

    @pytest.mark.asyncio
    async def test_question_engine_execute(self, clean_registry):
        module = clean_registry.get_module("question_engine")
        result = await module.execute({}, {"raw_input": "", "session_id": "test"})
        _assert_module_result(result, "question_engine")


# ---------------------------------------------------------------------------
# TestModulePassthrough
# ---------------------------------------------------------------------------

class TestModulePassthrough:

    @pytest.mark.asyncio
    async def test_disabled_module_passthrough(self, clean_registry):
        clean_registry.toggle("preranker", False)
        module = clean_registry.get_module("preranker")

        result = await module.passthrough({}, {"raw_input": "test", "session_id": "test"})

        assert isinstance(result, ModuleResult), (
            f"passthrough() must return ModuleResult, got {type(result)}"
        )
        assert result.status == "skipped", (
            f"Expected status='skipped' from passthrough(), got '{result.status}'"
        )


# ---------------------------------------------------------------------------
# TestPresets
# ---------------------------------------------------------------------------

class TestPresets:

    def test_preset_full_pipeline(self, clean_registry):
        clean_registry.apply_preset("full_pipeline")
        for module_id in EXPECTED_MODULE_IDS:
            assert clean_registry.is_enabled(module_id) is True, (
                f"Module '{module_id}' should be enabled after 'full_pipeline' preset"
            )

    def test_preset_parse_only(self, clean_registry):
        clean_registry.apply_preset("parse_only")
        for disabled_id in ("preranker", "evidence_gap", "llm_synthesizer"):
            assert clean_registry.is_enabled(disabled_id) is False, (
                f"Module '{disabled_id}' should be disabled after 'parse_only' preset"
            )

    def test_preset_direct_to_llm(self, clean_registry):
        clean_registry.apply_preset("direct_to_llm")
        # output_validator must stay enabled (required module)
        assert clean_registry.is_enabled("output_validator") is True, (
            "output_validator must remain enabled (required) after 'direct_to_llm' preset"
        )
        # Most other modules should be disabled
        non_required_modules = [m for m in EXPECTED_MODULE_IDS if m != "output_validator"]
        disabled_count = sum(
            1 for m in non_required_modules if not clean_registry.is_enabled(m)
        )
        assert disabled_count > 0, (
            "Expected most modules to be disabled after 'direct_to_llm' preset"
        )

    def test_invalid_preset_raises(self, clean_registry):
        with pytest.raises(ValueError):
            clean_registry.apply_preset("nonexistent_preset")


# ---------------------------------------------------------------------------
# TestPipelineRunner
# ---------------------------------------------------------------------------

class TestPipelineRunner:

    @pytest.mark.asyncio
    async def test_runner_executes_pipeline(self, clean_registry):
        from atl.modules.pipeline_runner import PipelineRunner, PipelineRunResult

        runner = PipelineRunner(clean_registry)
        result = await runner.run(
            raw_input=CRL_LOG,
            session_context={"session_id": "test-pipeline"},
        )

        assert isinstance(result, PipelineRunResult), (
            f"PipelineRunner.run() must return PipelineRunResult, got {type(result)}"
        )
        assert result.total_duration_ms > 0, (
            f"total_duration_ms must be > 0, got {result.total_duration_ms}"
        )
        assert result.module_results, (
            "module_results must not be empty"
        )
        assert isinstance(result.module_results, dict), (
            f"module_results must be a dict, got {type(result.module_results)}"
        )
        # Every registered module should have an entry
        for module_id in EXPECTED_MODULE_IDS:
            assert module_id in result.module_results, (
                f"module_results missing entry for '{module_id}'. "
                f"Keys present: {set(result.module_results.keys())}"
            )
