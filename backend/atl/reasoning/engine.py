"""Main reasoning engine orchestrator."""

import structlog
import time
from typing import AsyncGenerator, Optional

from atl.commands.renderer import CommandRenderer
from atl.reasoning.evidence_gap import EvidenceGapAnalyzer
from atl.reasoning.llm_synthesizer import LLMSynthesizer
from atl.reasoning.narrative import (
    build_degraded_citations,
    build_degraded_rationale,
    build_recommended_next_step,
)
from atl.reasoning.output_validator import OutputValidator
from atl.reasoning.preranker import Preranker
from atl.reasoning.prompt_templates import build_analysis_prompt
from atl.state.contradiction_detector import ContradictionDetector
from atl.state.session_state import SessionState

logger = structlog.get_logger()

# Import event_bus for diagnostics instrumentation.
# Wrapped in try/except so a missing module never breaks the pipeline.
try:
    from atl.diagnostics.events import event_bus as _event_bus
except Exception:  # noqa: BLE001
    _event_bus = None  # type: ignore[assignment]


class ReasoningEngine:
    """
    Orchestrates the full 5-step reasoning pipeline:
    1. Deterministic pre-ranking
    2. Evidence gap analysis
    3. Retrieval (structured only for now — unstructured is stubbed)
    4. Constrained LLM synthesis
    5. Policy validation
    """

    MAX_VALIDATION_RETRIES = 1
    RECENT_RECOMMENDATION_WINDOW = 3

    def __init__(self) -> None:
        self.preranker = Preranker()
        self.gap_analyzer = EvidenceGapAnalyzer()
        self.synthesizer = LLMSynthesizer()
        self.validator = OutputValidator()
        self.renderer = CommandRenderer()
        self.contradiction_detector = ContradictionDetector()

    async def analyze(
        self, state: SessionState, current_turn: int, trace_id: Optional[str] = None
    ) -> dict:
        """
        Run full pipeline and return HypothesisSnapshot-compatible dict.
        Returns a degraded response on failure rather than raising.
        """
        logger.info("reasoning.started", session_id=state.session_id, turn=current_turn)

        # --- Diagnostics: state_update ---
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(
                    trace_id, "state_update",
                    input_summary={"signals_count": len(state.observed_signals)},
                )
        except Exception:  # noqa: BLE001
            pass

        # Update contradictions
        state.contradictions = self.contradiction_detector.detect(state)

        try:
            if _event_bus and trace_id:
                _event_bus.complete_stage(
                    trace_id, "state_update",
                    output_summary={
                        "signals_count": len(state.observed_signals),
                        "contradictions_count": len(state.contradictions),
                    },
                )
        except Exception:  # noqa: BLE001
            pass

        # --- Diagnostics: knowledge_matching ---
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(
                    trace_id, "knowledge_matching",
                    input_summary={"signals_count": len(state.observed_signals)},
                )
        except Exception:  # noqa: BLE001
            pass

        # Step 1: Pre-rank
        prerank = self.preranker.rank(state)
        logger.info(
            "reasoning.prerank_complete",
            session_id=state.session_id,
            candidate_count=len(prerank.top_n),
        )

        try:
            if _event_bus and trace_id:
                _event_bus.complete_stage(
                    trace_id, "knowledge_matching",
                    output_summary={"candidates_count": len(prerank.top_n)},
                )
        except Exception:  # noqa: BLE001
            pass

        # --- Diagnostics: preranking ---
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(
                    trace_id, "preranking",
                    input_summary={"candidates_count": len(prerank.top_n)},
                )
                top = prerank.top_n[0] if prerank.top_n else None
                _event_bus.complete_stage(
                    trace_id, "preranking",
                    output_summary={
                        "top_hypothesis": top.entry.title if top else "none",
                        "top_score": round(top.score, 3) if top else 0,
                    },
                    confidence=top.confidence_band if top else None,
                )
        except Exception:  # noqa: BLE001
            pass

        # Step 2: Evidence gap analysis
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(
                    trace_id, "gap_analysis",
                    input_summary={"hypotheses_count": len(prerank.top_n)},
                )
        except Exception:  # noqa: BLE001
            pass

        gaps = self.gap_analyzer.analyze(
            top_hypotheses=prerank.top_n,
            commands_already_used=state.command_families_used,
            recently_recommended=state.recently_recommended,
        )

        try:
            if _event_bus and trace_id:
                top_gap = gaps[0].evidence_name if gaps else None
                _event_bus.complete_stage(
                    trace_id, "gap_analysis",
                    output_summary={
                        "gaps_count": len(gaps),
                        "top_gap": top_gap or "none",
                    },
                )
        except Exception:  # noqa: BLE001
            pass

        # Step 3: Build prompts (structured retrieval embedded in prompt)
        system_prompt, user_prompt = build_analysis_prompt(
            state=state,
            top_hypotheses=prerank.top_n,
            evidence_gaps=gaps,
            current_turn=current_turn,
        )

        # --- Diagnostics: llm_synthesis ---
        import time
        _llm_start = time.monotonic()
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(
                    trace_id, "llm_synthesis",
                    input_summary={"prompt_length": len(user_prompt)},
                )
        except Exception:  # noqa: BLE001
            pass

        # Step 4: LLM synthesis with retry
        _llm_error_code: str | None = None
        try:
            _synthesis_result = await self.synthesizer.synthesize(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                session_id=state.session_id,
                turn_number=current_turn,
            )
            llm_output = _synthesis_result.parsed if _synthesis_result is not None else None
        except Exception as _llm_exc:  # noqa: BLE001
            from atl.llm.errors import LLMError
            if isinstance(_llm_exc, LLMError):
                _llm_error_code = _llm_exc.error_code
                logger.warning(
                    "reasoning.llm_error",
                    session_id=state.session_id,
                    error_code=_llm_error_code,
                    message=_llm_exc.user_message,
                )
            else:
                logger.error("reasoning.llm_unexpected", error=str(_llm_exc))
            llm_output = None

        _llm_ms = int((time.monotonic() - _llm_start) * 1000)

        if llm_output is None:
            try:
                if _event_bus and trace_id:
                    _event_bus.complete_stage(
                        trace_id, "llm_synthesis",
                        output_summary={"status": "unavailable", "latency_ms": _llm_ms},
                        warnings=["LLM synthesis unavailable — using degraded response"],
                    )
            except Exception:  # noqa: BLE001
                pass
            degraded_reason = f"llm_{_llm_error_code}" if _llm_error_code else "llm_failed"
            return self._degraded_response(state, prerank, gaps, current_turn, degraded_reason)

        try:
            if _event_bus and trace_id:
                _event_bus.complete_stage(
                    trace_id, "llm_synthesis",
                    output_summary={"status": "available", "latency_ms": _llm_ms},
                )
        except Exception:  # noqa: BLE001
            pass

        # Inject current turn number
        llm_output["after_turn"] = current_turn

        # --- Diagnostics: policy_validation ---
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(
                    trace_id, "policy_validation",
                    input_summary={"hypotheses_count": len(llm_output.get("hypotheses", []))},
                )
        except Exception:  # noqa: BLE001
            pass

        # Step 5: Validate
        is_valid, errors, cleaned = self.validator.validate(
            output=llm_output,
            session_state=state,
            recently_recommended=state.recently_recommended,
        )

        if not is_valid:
            logger.warning(
                "reasoning.policy_violation",
                session_id=state.session_id,
                errors=[str(e) for e in errors],
            )

            # Retry once with error context
            retry_prompt = (
                user_prompt
                + "\n\nVALIDATION ERRORS FROM PREVIOUS ATTEMPT:\n"
                + "\n".join(str(e) for e in errors)
            )
            _retry_result = await self.synthesizer.synthesize(
                system_prompt=system_prompt,
                user_prompt=retry_prompt,
                session_id=state.session_id,
                turn_number=current_turn,
            )
            retry_output = _retry_result.parsed if _retry_result is not None else None

            if retry_output:
                retry_output["after_turn"] = current_turn
                is_valid, errors, cleaned = self.validator.validate(
                    retry_output, state, state.recently_recommended
                )

            if not is_valid:
                try:
                    if _event_bus and trace_id:
                        _event_bus.complete_stage(
                            trace_id, "policy_validation",
                            output_summary={"result": "failed"},
                            errors=[str(e) for e in errors],
                        )
                except Exception:  # noqa: BLE001
                    pass
                return self._degraded_response(
                    state, prerank, gaps, current_turn, "validation_failed"
                )

        try:
            if _event_bus and trace_id:
                _event_bus.complete_stage(
                    trace_id, "policy_validation",
                    output_summary={"result": "passed"},
                )
        except Exception:  # noqa: BLE001
            pass

        # Track recommendation
        if cleaned.get("recommended_next_step"):
            family = cleaned["recommended_next_step"].get("command_family")
            if family:
                rec_window = state.recently_recommended
                rec_window.append(family)
                state.recently_recommended = rec_window[-self.RECENT_RECOMMENDATION_WINDOW :]

        # --- Diagnostics: response_assembly ---
        try:
            if _event_bus and trace_id:
                _event_bus.start_stage(trace_id, "response_assembly")
                _event_bus.complete_stage(
                    trace_id, "response_assembly",
                    output_summary={
                        "hypotheses_count": len(cleaned.get("hypotheses", [])),
                    },
                )
        except Exception:  # noqa: BLE001
            pass

        return cleaned

    async def analyze_stepwise(
        self, state: SessionState, current_turn: int
    ) -> AsyncGenerator[dict, None]:
        """
        Same logic as analyze(), but yields intermediate stage results.
        Each yield: {"stage": str, "status": "start"|"complete"|"error", "output": dict, "duration_ms": int}
        """
        signal_count = len(state.signals) if hasattr(state, "signals") else 0

        # Stage: contradiction_detection
        t0 = time.perf_counter()
        yield {"stage": "contradiction_detection", "status": "start",
               "input_summary": f"Checking {signal_count} signals for mutual contradictions"}
        state.contradictions = self.contradiction_detector.detect(state)
        c_count = len(state.contradictions)
        yield {
            "stage": "contradiction_detection", "status": "complete",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"{c_count} contradiction{'s' if c_count != 1 else ''} found" if c_count else "No contradictions — signals are consistent",
            "output": {
                "contradictions_found": c_count,
                "details": [{"a": c.signal_a_name, "b": c.signal_b_name, "desc": c.description} for c in state.contradictions[:3]] if state.contradictions else [],
            }
        }

        # Stage: knowledge_matching
        t0 = time.perf_counter()
        yield {"stage": "knowledge_matching", "status": "start",
               "input_summary": f"Scoring {signal_count} signals against knowledge base entries"}
        prerank = self.preranker.rank(state)
        yield {
            "stage": "knowledge_matching", "status": "complete",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"{len(prerank.scored_hypotheses)} entries evaluated, top {len(prerank.top_n)} selected",
            "output": {
                "candidates_evaluated": len(prerank.scored_hypotheses),
                "top_hypotheses": [
                    {
                        "id": h.entry.id,
                        "title": h.entry.title,
                        "score": round(h.score, 2),
                        "confidence": h.confidence_band,
                    }
                    for h in prerank.top_n
                ]
            }
        }

        # Stage: gap_analysis
        t0 = time.perf_counter()
        yield {"stage": "gap_analysis", "status": "start",
               "input_summary": f"Analyzing evidence gaps for top {len(prerank.top_n)} hypotheses"}
        gaps = self.gap_analyzer.analyze(
            top_hypotheses=prerank.top_n,
            commands_already_used=state.command_families_used,
            recently_recommended=state.recently_recommended,
        )
        yield {
            "stage": "gap_analysis", "status": "complete",
            "duration_ms": round((time.perf_counter() - t0) * 1000, 2),
            "summary": f"{len(gaps)} evidence gap{'s' if len(gaps) != 1 else ''}" + (f" — top: {gaps[0].command_family}" if gaps else ""),
            "output": {
                "gaps_found": len(gaps),
                "recommendations": [
                    {"command": g.command_family, "evidence": g.evidence_name, "priority": g.priority}
                    for g in gaps[:3]
                ]
            }
        }

        # Stage: llm_synthesis
        t0 = time.perf_counter()
        yield {"stage": "llm_synthesis", "status": "start",
               "input_summary": f"Sending {len(prerank.top_n)} hypotheses + {len(gaps)} gaps to LLM for reasoning"}

        system_prompt, user_prompt = build_analysis_prompt(
            state=state, top_hypotheses=prerank.top_n,
            evidence_gaps=gaps, current_turn=current_turn,
        )

        _llm_error_code = None
        synthesis_result = None
        try:
            synthesis_result = await self.synthesizer.synthesize(
                system_prompt=system_prompt, user_prompt=user_prompt,
                session_id=state.session_id, turn_number=current_turn,
            )
            llm_output = synthesis_result.parsed if synthesis_result else None
        except Exception as exc:  # noqa: BLE001
            from atl.llm.errors import LLMError
            _llm_error_code = exc.error_code if isinstance(exc, LLMError) else "unknown"
            llm_output = None

        llm_ms = round((time.perf_counter() - t0) * 1000, 2)

        try:
            from atl.config import get_settings as _gs
            _s = _gs()
            provider_name = _s.active_provider
            model_name = _s.active_model
        except Exception:  # noqa: BLE001
            provider_name = "unknown"
            model_name = "unknown"

        if llm_output is None:
            yield {
                "stage": "llm_synthesis", "status": "error",
                "duration_ms": llm_ms,
                "summary": f"LLM failed ({_llm_error_code or 'unknown'}) — falling back to deterministic ranking",
                "output": {
                    "error_code": _llm_error_code or "llm_failed",
                    "provider_attempted": provider_name,
                    "model_attempted": model_name,
                    "fallback": "deterministic_prerank",
                    "raw_response_preview": (synthesis_result.raw_response[:500] if synthesis_result else None),
                    "prompt_preview": user_prompt[:300] + "…",
                }
            }
            degraded = self._degraded_response(
                state, prerank, gaps, current_turn,
                f"llm_{_llm_error_code}" if _llm_error_code else "llm_failed"
            )
            yield {"stage": "final_result", "status": "complete", "output": degraded}
            return

        yield {
            "stage": "llm_synthesis", "status": "complete",
            "duration_ms": llm_ms,
            "summary": f"Synthesized by {provider_name}/{model_name} in {llm_ms}ms",
            "output": {
                "provider": provider_name,
                "model": model_name,
                "prompt_system": (synthesis_result.system_prompt[:200] + "…") if synthesis_result else "",
                "prompt_user_preview": (synthesis_result.user_prompt[:500] + "…") if synthesis_result else "",
                "raw_response_preview": (synthesis_result.raw_response[:800]) if synthesis_result else "",
                "parsed_keys": list(llm_output.keys()) if llm_output else [],
                "primary_finding_preview": str(llm_output.get("primary_finding", ""))[:200] if llm_output else "",
            }
        }

        # Stage: policy_validation
        t0 = time.perf_counter()
        yield {"stage": "policy_validation", "status": "start",
               "input_summary": "Validating LLM output against safety and quality policies"}

        llm_output["after_turn"] = current_turn
        is_valid, errors, cleaned = self.validator.validate(
            llm_output, state, state.recently_recommended
        )

        if not is_valid:
            retry_prompt = user_prompt + "\n\nVALIDATION ERRORS:\n" + "\n".join(str(e) for e in errors)
            try:
                retry_result = await self.synthesizer.synthesize(
                    system_prompt=system_prompt, user_prompt=retry_prompt,
                    session_id=state.session_id, turn_number=current_turn,
                )
                if retry_result and retry_result.parsed:
                    retry_output = retry_result.parsed
                    retry_output["after_turn"] = current_turn
                    is_valid, errors, cleaned = self.validator.validate(
                        retry_output, state, state.recently_recommended
                    )
                    if is_valid:
                        llm_output = cleaned or retry_output
            except Exception:  # noqa: BLE001
                pass

        val_ms = round((time.perf_counter() - t0) * 1000, 2)

        if not is_valid:
            yield {
                "stage": "policy_validation", "status": "error",
                "duration_ms": val_ms,
                "summary": f"⚠ {len(errors)} validation issues — falling back to deterministic ranking",
                "output": {"valid": False, "errors": [str(e) for e in errors[:3]]}
            }
            degraded = self._degraded_response(state, prerank, gaps, current_turn, "validation_failed")
            yield {"stage": "final_result", "status": "complete", "output": degraded}
            return

        yield {
            "stage": "policy_validation", "status": "complete",
            "duration_ms": val_ms,
            "summary": "✓ Output passed validation",
            "output": {
                "valid": is_valid,
                "errors": [],
                "fields_cleaned": list(cleaned.keys()) if isinstance(cleaned, dict) else [],
            }
        }

        # Track recommendation
        final = cleaned or llm_output
        if final.get("recommended_next_step"):
            family = final["recommended_next_step"].get("command_family")
            if family:
                rec_window = state.recently_recommended
                rec_window.append(family)
                state.recently_recommended = rec_window[-self.RECENT_RECOMMENDATION_WINDOW:]

        # Final result
        final["contradictions"] = [
            {
                "signal_a": c.signal_a_name, "value_a": c.signal_a_value,
                "signal_b": c.signal_b_name, "value_b": c.signal_b_value,
                "description": c.description,
            }
            for c in state.contradictions
        ]
        yield {"stage": "final_result", "status": "complete", "output": final}

    def _degraded_response(
        self, state: SessionState, prerank, gaps, current_turn: int, reason: str
    ) -> dict:
        """Return a degraded but valid response when pipeline fails."""
        logger.warning(
            "reasoning.degraded_response",
            session_id=state.session_id,
            reason=reason,
        )

        ctx = state.triage
        env = state.environment

        total_candidates = len(prerank.top_n)
        hypotheses = []
        for i, hyp in enumerate(prerank.top_n[:3], 1):
            hypotheses.append(
                {
                    "id": hyp.entry.id,
                    "rank": i,
                    "label": hyp.entry.title,
                    "title": hyp.entry.title,
                    "score": round(hyp.score, 2),
                    "confidence_band": hyp.confidence_band,
                    "supporting_evidence": hyp.supporting_signals,
                    "contradicting_evidence": hyp.contradicting_signals,
                    "missing_evidence": [
                        {
                            "evidence": t.get("evidence_name", ""),
                            "command_family": t.get("command_family", ""),
                            "priority": t.get("priority", "medium"),
                        }
                        for t in hyp.entry.missing_evidence_targets[:3]
                    ],
                    "rationale": build_degraded_rationale(
                        hyp=hyp,
                        rank=i,
                        total_candidates=total_candidates,
                        reason=reason,
                        product_version=env.product_version,
                    ),
                }
            )

        top = prerank.top_n[0] if prerank.top_n else None
        recommended = build_recommended_next_step(gaps, top)
        citations = build_degraded_citations(top)

        # Build contradictions list for API response
        contradictions_list = [
            {
                "signal_a": c.signal_a_name,
                "value_a": c.signal_a_value,
                "signal_b": c.signal_b_name,
                "value_b": c.signal_b_value,
                "description": c.description,
            }
            for c in state.contradictions
        ]

        # Build a human-readable primary finding for the degraded case
        if top:
            primary = (
                f"Based on deterministic scoring of {total_candidates} knowledge base entries, "
                f"the most likely issue is: {top.entry.title} "
                f"(confidence: {top.confidence_band}). "
                f"LLM synthesis was unavailable ({reason}), so this analysis is based on signal matching only."
            )
        else:
            signal_count = len(state.observed_signals)
            primary = (
                f"Extracted {signal_count} signals from the provided logs. "
                f"No knowledge base entries matched the current evidence pattern. "
                f"LLM synthesis was unavailable ({reason}). "
                f"Please provide additional logs or triage context to narrow the diagnosis."
            )

        return {
            "primary_finding": primary,
            "confidence": top.confidence_band if top else "low",
            "after_turn": current_turn,
            "environment": {
                "version": env.product_version,
                "deployment_mode": env.deployment_mode,
                "environment_confidence": env.environment_confidence,
            },
            "triage_context": {
                "peer_ip": ctx.peer_ip,
                "issue_mode": ctx.issue_mode,
                "ike_version": ctx.ike_version,
                "was_working_before": ctx.was_working_before,
                "change_type": ctx.change_type,
            },
            "hypotheses": hypotheses,
            "recommended_next_step": recommended,
            "citations": citations,
            "contradictions": contradictions_list,
            "decision_tree_position": (
                top.entry.decision_tree_position if top else "§3.1"
            ),
            "reasoning_trace": (
                f"Deterministic analysis — {total_candidates} candidate(s) evaluated. "
                f"{'LLM synthesis unavailable.' if reason == 'llm_failed' else f'Reason: {reason}.'}"
            ),
            "_degraded": True,
            "_degraded_reason": reason,
        }
