"""
Thin module wrappers for every existing ATL pipeline component.

These do NOT rewrite any existing logic — they wrap the existing classes
so each stage becomes a toggleable, inspectable module in the pipeline GUI.
"""
from __future__ import annotations

import time
from typing import Any

from atl.modules.base import BaseModule, ModuleCategory, ModuleInfo, ModuleResult


# ---------------------------------------------------------------------------
# Ingestion modules
# ---------------------------------------------------------------------------

class LogDetectorModule(BaseModule):
    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="log_detector",
            display_name="Log Detector",
            category=ModuleCategory.INGESTION,
            description="Identifies the type of log (iked.elg, fw_monitor, vpn debug, etc.)",
            accepts_input="Raw text input",
            produces_output="log_type string (e.g. 'iked_elg', 'unknown_log')",
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            from atl.log_analysis.log_detector import detect_log_type
            raw = context.get("raw_input", "")
            log_type = detect_log_type(raw)
            return ModuleResult(
                module_id="log_detector",
                status="success",
                data={"log_type": log_type},
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"detected": log_type},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="log_detector", status="error",
                                data={}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


class SegmenterModule(BaseModule):
    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="segmenter",
            display_name="Segmenter",
            category=ModuleCategory.INGESTION,
            description="Splits transcript at shell prompts into individual command/output turns",
            accepts_input="Raw transcript text",
            produces_output="List of (command, output) turn segments",
            depends_on=["log_detector"],
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            from atl.ingestion.segmenter import segment
            raw = context.get("raw_input", "")
            segments = segment(raw)
            return ModuleResult(
                module_id="segmenter",
                status="success",
                data={"segments": [{"command": s[0], "output": s[1]} for s in segments]},
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"segment_count": len(segments)},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="segmenter", status="error",
                                data={}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


class MetadataExtractorModule(BaseModule):
    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="metadata_extractor",
            display_name="Metadata Extractor",
            category=ModuleCategory.INGESTION,
            description="Extracts product version, peer IP, IKE version from the transcript",
            accepts_input="Raw transcript or log text",
            produces_output="product_version, peer_ip, ike_version, deployment_mode",
            depends_on=["segmenter"],
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            from atl.ingestion.metadata_extractor import extract_metadata
            raw = context.get("raw_input", "")
            meta = extract_metadata(raw)
            return ModuleResult(
                module_id="metadata_extractor",
                status="success",
                data=meta if isinstance(meta, dict) else meta.__dict__,
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"product_version": getattr(meta, "product_version", None)},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="metadata_extractor", status="error",
                                data={}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


# ---------------------------------------------------------------------------
# Intelligence modules
# ---------------------------------------------------------------------------

class InputClassifierModule(BaseModule):
    def __init__(self) -> None:
        from atl.intelligence.input_classifier import InputClassifier
        self._clf = InputClassifier()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="input_classifier",
            display_name="Input Classifier",
            category=ModuleCategory.INTELLIGENCE,
            description="Identifies content type: log_file, transcript, natural_language, single_command_output",
            accepts_input="Raw text input",
            produces_output="content_type, log_type, confidence, line_count",
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            raw = context.get("raw_input", "")
            result = self._clf.classify(raw)
            return ModuleResult(
                module_id="input_classifier",
                status="success",
                data={
                    "content_type": result.content_type,
                    "log_type": result.log_type,
                    "confidence": result.confidence,
                    "line_count": result.line_count,
                    "detected_command_family": result.detected_command_family,
                },
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"content_type": result.content_type, "confidence": result.confidence},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="input_classifier", status="error",
                                data={}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


class TriageExtractorModule(BaseModule):
    def __init__(self) -> None:
        from atl.intelligence.triage_extractor import TriageExtractor
        self._extractor = TriageExtractor()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="triage_extractor",
            display_name="Triage Extractor",
            category=ModuleCategory.INTELLIGENCE,
            description="Extracts triage fields (peer IP, issue mode, IKE version) from natural language",
            accepts_input="Natural language description of the issue",
            produces_output="peer_ip, issue_mode, ike_version, was_working_before",
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            raw = context.get("raw_input", "")
            fields = self._extractor.extract(raw)
            return ModuleResult(
                module_id="triage_extractor",
                status="success",
                data={k: v for k, v in fields.items() if v is not None} if isinstance(fields, dict) else {},
                duration_ms=(time.monotonic() - t0) * 1000,
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="triage_extractor", status="error",
                                data={}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


# ---------------------------------------------------------------------------
# Parsing modules
# ---------------------------------------------------------------------------

class ParserDispatcherModule(BaseModule):
    def __init__(self) -> None:
        from atl.parsers.dispatcher import ParserDispatcher
        self._dispatcher = ParserDispatcher()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="parser_dispatcher",
            display_name="Parser Dispatcher",
            category=ModuleCategory.PARSING,
            description="Routes command output to the appropriate parser; extracts structured signals",
            accepts_input="command string + output text",
            produces_output="List of ExtractedSignal (name, value, confidence, extractor)",
            depends_on=["input_classifier"],
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            raw = context.get("raw_input", "")
            clf_data = (input_data.get("input_classifier") or ModuleResult("", "", {})).data or {}
            log_det_data = (input_data.get("log_detector") or ModuleResult("", "", {})).data or {}

            # Route by detected log type first, then fall back to command-family dispatcher
            log_type = log_det_data.get("log_type", clf_data.get("log_type", ""))
            all_signals: list[dict] = []
            parser_used = "dispatcher"

            if log_type == "ikev2_trace":
                from atl.log_analysis.ikev2_trace_parser import parse_ikev2_trace
                trace_result = parse_ikev2_trace(raw)
                all_signals = trace_result.signals
                parser_used = "ikev2_trace_parser"
            elif log_type in ("iked_elg", "vpnd_elg"):
                from atl.log_analysis.iked_parser import IkedParser
                iked_result = IkedParser().parse("cat iked.elg", raw)
                all_signals = [
                    {"signal_name": s.signal_name, "signal_value": s.signal_value,
                     "confidence": s.confidence, "extractor": s.extractor}
                    for s in (iked_result.signals if hasattr(iked_result, "signals") else [])
                ]
                parser_used = "iked_parser"
            else:
                command = clf_data.get("detected_command_family", "cat log.elg")
                result = self._dispatcher.dispatch(command=command, output=raw)
                all_signals = [
                    {"signal_name": s.signal_name, "signal_value": s.signal_value,
                     "confidence": s.confidence, "extractor": s.extractor}
                    for s in result.signals
                ]
                parser_used = result.parser_name if hasattr(result, "parser_name") else "dispatcher"

            return ModuleResult(
                module_id="parser_dispatcher",
                status="success",
                data={"signals": all_signals},
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"signal_count": len(all_signals), "parser_used": parser_used, "log_type": log_type},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="parser_dispatcher", status="error",
                                data={"signals": []}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


# ---------------------------------------------------------------------------
# Reasoning modules
# ---------------------------------------------------------------------------

class PrerankerModule(BaseModule):
    def __init__(self) -> None:
        from atl.reasoning.preranker import Preranker
        self._preranker = Preranker()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="preranker",
            display_name="Pre-ranker",
            category=ModuleCategory.REASONING,
            description="Scores all knowledge base hypotheses against observed signals — no LLM needed",
            accepts_input="SessionState with observed signals",
            produces_output="Ranked list of hypotheses with scores and confidence bands",
            depends_on=["parser_dispatcher"],
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            from atl.state.session_state import SessionStateManager
            session_id = context.get("session_id", "pipeline_runner")
            signals = _collect_signals(input_data)
            state = SessionStateManager.get_or_create(session_id)
            state.update_from_signals(signals)
            prerank = self._preranker.rank(state)
            top = [
                {"id": h.entry.id, "title": h.entry.title,
                 "score": round(h.score, 3), "confidence_band": h.confidence_band}
                for h in prerank.top_n[:5]
            ]
            return ModuleResult(
                module_id="preranker",
                status="success",
                data={"top_hypotheses": top, "prerank_result": prerank},
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"candidate_count": len(prerank.top_n),
                          "top": top[0]["title"] if top else "none"},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="preranker", status="error",
                                data={}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


class EvidenceGapModule(BaseModule):
    def __init__(self) -> None:
        from atl.reasoning.evidence_gap import EvidenceGapAnalyzer
        self._analyzer = EvidenceGapAnalyzer()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="evidence_gap",
            display_name="Evidence Gap Analyzer",
            category=ModuleCategory.REASONING,
            description="Finds missing evidence for top hypotheses; suggests which commands to run next",
            accepts_input="Pre-ranked hypotheses",
            produces_output="Prioritized list of evidence gaps with associated commands",
            depends_on=["preranker"],
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            prerank_result = (input_data.get("preranker") or ModuleResult("", "", {})).data or {}
            prerank = prerank_result.get("prerank_result")
            if prerank is None:
                return ModuleResult(module_id="evidence_gap", status="skipped",
                                    data={"gaps": []}, duration_ms=0.0,
                                    metadata={"reason": "no_prerank_result"})
            gaps = self._analyzer.analyze(
                top_hypotheses=prerank.top_n,
                commands_already_used=[],
                recently_recommended=[],
            )
            gap_list = [
                {"evidence_name": g.evidence_name, "command_family": g.command_family,
                 "priority": g.priority}
                for g in gaps[:5]
            ]
            return ModuleResult(
                module_id="evidence_gap",
                status="success",
                data={"gaps": gap_list, "raw_gaps": gaps},
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"gap_count": len(gaps), "top_gap": gap_list[0]["evidence_name"] if gap_list else "none"},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="evidence_gap", status="error",
                                data={"gaps": []}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


class LLMSynthesizerModule(BaseModule):
    def __init__(self) -> None:
        from atl.reasoning.llm_synthesizer import LLMSynthesizer
        self._synthesizer = LLMSynthesizer()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="llm_synthesizer",
            display_name="LLM Synthesizer",
            category=ModuleCategory.REASONING,
            description="Sends structured context to the active LLM for hypothesis synthesis and rationale",
            accepts_input="Pre-ranked hypotheses + evidence gaps",
            produces_output="LLM-synthesized hypothesis ranking with rationale",
            depends_on=["preranker", "evidence_gap"],
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            from atl.state.session_state import SessionStateManager
            from atl.reasoning.prompt_templates import build_analysis_prompt
            session_id = context.get("session_id", "pipeline_runner")
            state = SessionStateManager.get_or_create(session_id)
            prerank = (input_data.get("preranker") or ModuleResult("", "", {})).data or {}
            prerank_result = prerank.get("prerank_result")
            if prerank_result is None:
                return ModuleResult(module_id="llm_synthesizer", status="skipped",
                                    data=None, duration_ms=0.0)
            gap_data = (input_data.get("evidence_gap") or ModuleResult("", "", {})).data or {}
            gaps = gap_data.get("raw_gaps", [])
            system_prompt, user_prompt = build_analysis_prompt(
                state=state, top_hypotheses=prerank_result.top_n,
                evidence_gaps=gaps, current_turn=0,
            )
            result = await self._synthesizer.synthesize(
                system_prompt=system_prompt, user_prompt=user_prompt,
                session_id=session_id, turn_number=0,
            )
            return ModuleResult(
                module_id="llm_synthesizer",
                status="success" if result else "error",
                data=result,
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"synthesized": result is not None},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="llm_synthesizer", status="error",
                                data=None, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


class OutputValidatorModule(BaseModule):
    def __init__(self) -> None:
        from atl.reasoning.output_validator import OutputValidator
        self._validator = OutputValidator()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="output_validator",
            display_name="Output Validator",
            category=ModuleCategory.REASONING,
            description="Validates LLM output: checks JSON schema, command safety, deduplication",
            accepts_input="LLM synthesis output dict",
            produces_output="Validated and cleaned output dict",
            depends_on=["llm_synthesizer"],
            is_required=True,
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            from atl.state.session_state import SessionStateManager
            session_id = context.get("session_id", "pipeline_runner")
            state = SessionStateManager.get_or_create(session_id)
            llm_data = (input_data.get("llm_synthesizer") or ModuleResult("", "", {})).data
            if not llm_data:
                return ModuleResult(module_id="output_validator", status="skipped",
                                    data=None, duration_ms=0.0)
            is_valid, errors, cleaned = self._validator.validate(
                output=llm_data, session_state=state, recently_recommended=[],
            )
            return ModuleResult(
                module_id="output_validator",
                status="success" if is_valid else "error",
                data=cleaned,
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"valid": is_valid, "errors": [str(e) for e in errors]},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="output_validator", status="error",
                                data=None, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


# ---------------------------------------------------------------------------
# Output modules
# ---------------------------------------------------------------------------

class QuestionEngineModule(BaseModule):
    def __init__(self) -> None:
        from atl.intelligence.question_engine import QuestionEngine
        self._engine = QuestionEngine()

    def get_info(self) -> ModuleInfo:
        return ModuleInfo(
            module_id="question_engine",
            display_name="Question Engine",
            category=ModuleCategory.OUTPUT,
            description="Generates the next 1-2 targeted triage questions based on what's still unknown",
            accepts_input="Known triage fields + extracted signals",
            produces_output="Up to 2 prioritized questions for the user",
        )

    async def execute(self, input_data: dict, context: dict) -> ModuleResult:
        t0 = time.monotonic()
        try:
            known_fields = context.get("known_fields", {})
            signals = context.get("all_signals", {})
            questions = self._engine.next_questions(
                known_fields=known_fields, signals=signals, max_questions=2,
            )
            return ModuleResult(
                module_id="question_engine",
                status="success",
                data={"questions": questions},
                duration_ms=(time.monotonic() - t0) * 1000,
                metadata={"question_count": len(questions)},
            )
        except Exception as exc:  # noqa: BLE001
            return ModuleResult(module_id="question_engine", status="error",
                                data={"questions": []}, duration_ms=(time.monotonic() - t0) * 1000,
                                error=str(exc))


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _collect_signals(input_data: dict) -> list[dict]:
    """Pull signals from parser_dispatcher result if present."""
    dispatcher_result = input_data.get("parser_dispatcher")
    if not dispatcher_result:
        return []
    data = dispatcher_result.data if hasattr(dispatcher_result, "data") else {}
    return data.get("signals", []) if isinstance(data, dict) else []
