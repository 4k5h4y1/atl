"""
PipelineRunner — executes the module pipeline dynamically.

This is the new orchestrator. It respects the enabled/disabled state of each
module from the ModuleRegistry. Disabled modules are bypassed (data passes
through unchanged). A trace_callback fires after each module for real-time GUI.

The existing /message endpoint is NOT replaced — this runner is invoked via
the /api/v1/modules/run endpoint and powers the visual pipeline builder.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any, Callable, Coroutine, Optional

import structlog

from atl.modules.base import ModuleResult
from atl.modules.registry import ModuleRegistry

logger = structlog.get_logger(__name__)

TraceCallback = Callable[[str, str, dict], Coroutine[Any, Any, None]]


@dataclass
class PipelineRunResult:
    """The output of a full pipeline run."""
    module_results: dict[str, ModuleResult]   # {module_id: ModuleResult}
    final_output: dict                         # compiled response for the API
    total_duration_ms: float = 0.0
    is_degraded: bool = False
    degraded_reason: Optional[str] = None


@dataclass
class DirectLLMResult:
    """Output of a direct-to-LLM bypass run."""
    text: str
    model: str
    provider: str
    latency_ms: Optional[float] = None
    is_degraded: bool = False
    error: Optional[str] = None


class PipelineRunner:
    """
    Executes the ATL pipeline module-by-module.

    Think of this as a live policy evaluation:
    - Each module is a blade
    - Disabled blades are bypassed
    - Results flow from stage to stage
    - Real-time callbacks power the visual pipeline animator
    """

    def __init__(self, registry: ModuleRegistry) -> None:
        self.registry = registry

    async def run(
        self,
        raw_input: str,
        session_context: dict,
        trace_callback: Optional[TraceCallback] = None,
    ) -> PipelineRunResult:
        """
        Execute the full pipeline.

        raw_input: The text the user submitted
        session_context: session_id, known_fields, signals, etc.
        trace_callback: async callback(module_id, status, metadata) — for live GUI updates
        """
        import time
        t_total = time.monotonic()

        context = {
            "raw_input": raw_input,
            **session_context,
        }

        results: dict[str, ModuleResult] = {}
        pipeline = self.registry.get_pipeline_order()
        is_degraded = False
        degraded_reason: Optional[str] = None

        for module_id in pipeline:
            module = self.registry.get_module(module_id)

            if not self.registry.is_enabled(module_id):
                result = await module.passthrough(results, context)
            else:
                try:
                    result = await module.execute(results, context)
                except Exception as exc:  # noqa: BLE001
                    result = ModuleResult(
                        module_id=module_id,
                        status="error",
                        data=None,
                        error=str(exc),
                    )

            results[module_id] = result

            if trace_callback:
                try:
                    await trace_callback(module_id, result.status, result.metadata)
                except Exception:  # noqa: BLE001
                    pass

            if result.status == "error":
                logger.warning("pipeline_runner.module_error",
                               module=module_id, error=result.error)
                if module_id == "llm_synthesizer":
                    is_degraded = True
                    degraded_reason = result.error

        total_ms = (time.monotonic() - t_total) * 1000
        final = self._compile_output(results)

        return PipelineRunResult(
            module_results=results,
            final_output=final,
            total_duration_ms=total_ms,
            is_degraded=is_degraded,
            degraded_reason=degraded_reason,
        )

    async def run_direct_to_llm(
        self,
        raw_input: str,
        system_prompt: Optional[str] = None,
    ) -> DirectLLMResult:
        """
        Bypass ALL modules. Send raw input directly to the active LLM.

        This is the "Direct to LLM" preset — useful for getting a quick
        AI analysis without any pre-processing or signal extraction.
        """
        default_system = (
            "You are an expert Check Point VPN troubleshooting engineer. "
            "Analyze the following and provide:\n"
            "1. What type of log/output this is\n"
            "2. Key error patterns or anomalies\n"
            "3. Root cause hypothesis with confidence\n"
            "4. Recommended next troubleshooting steps\n"
            "Be specific and reference actual log entries where possible."
        )

        try:
            from atl.llm.client import LLMClient
            client = LLMClient()
            import time
            t0 = time.monotonic()
            response = await client.complete(
                system=system_prompt or default_system,
                user=raw_input,
                max_tokens=2048,
            )
            return DirectLLMResult(
                text=response.text,
                model=response.model,
                provider=response.provider,
                latency_ms=(time.monotonic() - t0) * 1000,
            )
        except Exception as exc:  # noqa: BLE001
            from atl.llm.errors import LLMError
            if isinstance(exc, LLMError):
                return DirectLLMResult(
                    text="",
                    model="",
                    provider="",
                    is_degraded=True,
                    error=exc.user_message,
                )
            return DirectLLMResult(
                text="",
                model="",
                provider="",
                is_degraded=True,
                error=str(exc),
            )

    def _compile_output(self, results: dict[str, ModuleResult]) -> dict:
        """Compile module results into a structured response dict."""
        output: dict = {}

        # Signals from parser
        parser_result = results.get("parser_dispatcher")
        if parser_result and parser_result.status == "success":
            output["signals"] = parser_result.data.get("signals", []) if parser_result.data else []

        # Classification
        clf_result = results.get("input_classifier")
        if clf_result and clf_result.status == "success":
            output["classification"] = clf_result.data

        # Hypotheses from LLM or preranker (fallback)
        llm_result = results.get("output_validator")
        prerank_result = results.get("preranker")

        if llm_result and llm_result.status == "success" and llm_result.data:
            output["analysis"] = llm_result.data
        elif prerank_result and prerank_result.status == "success":
            top = prerank_result.data.get("top_hypotheses", []) if prerank_result.data else []
            output["analysis"] = {"hypotheses": top, "_degraded": True}

        # Questions
        q_result = results.get("question_engine")
        if q_result and q_result.status == "success":
            output["questions"] = q_result.data.get("questions", []) if q_result.data else []

        # Stage timing for the GUI
        output["stage_timings"] = {
            mid: {"status": r.status, "duration_ms": round(r.duration_ms, 1),
                  "metadata": r.metadata}
            for mid, r in results.items()
        }

        return output
