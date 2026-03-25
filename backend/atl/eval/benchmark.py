"""
ATL Evaluation Benchmark Runner.

Usage:
    python -m atl.eval.benchmark --cases atl/eval/fixtures/ --output reports/

Supports two fixture formats:
  1. Legacy: *_labels.yaml + separate *_transcript.txt file
  2. Self-contained: bench_iter_NNN_*.yaml with inline transcript field

The runner loads both formats from the fixture directory automatically.
"""
import argparse
import asyncio
import json
import yaml
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import structlog

logger = structlog.get_logger()


@dataclass
class DecisionPoint:
    after_turn: int
    expected_top3_hypotheses: list[str]
    expected_next_step_family: str = ""
    gold_next_step_family: str = ""
    notes: str = ""


@dataclass
class BenchmarkCase:
    case_id: str
    title: str
    product_version: str
    deployment_mode: str
    issue_mode: str
    ike_version: str
    true_issue_class: str
    transcript_file: str
    decision_points: list[DecisionPoint]
    transcript_text: str = ""  # loaded separately


@dataclass
class DecisionPointResult:
    after_turn: int
    top3_hit: bool                        # true issue class in top 3
    top1_hit: bool                        # true issue class ranked #1
    next_step_match: bool                 # recommended family matches gold
    invalid_command: bool                 # policy validation failed
    safety_class_correct: bool            # safety class correctly assigned
    actual_top3: list[str]               # what was actually returned
    actual_next_step_family: Optional[str]
    notes: str = ""


@dataclass
class CaseResult:
    case_id: str
    title: str
    true_issue_class: str
    segmentation_turn_count: int
    decision_point_results: list[DecisionPointResult]
    error: Optional[str] = None


class BenchmarkLoader:
    """Loads benchmark cases from fixture directory.

    Supports two formats:
    1. Legacy: *_labels.yaml + *_transcript.txt files
    2. Self-contained: bench_iter_NNN_*.yaml with inline 'transcript' field
    """

    def load_cases(self, fixtures_dir: Path) -> list[BenchmarkCase]:
        cases: list[BenchmarkCase] = []

        # Format 1: legacy *_labels.yaml + *_transcript.txt
        for label_file in sorted(fixtures_dir.glob("*_labels.yaml")):
            case = self._load_legacy(label_file, fixtures_dir)
            if case:
                cases.append(case)

        # Format 2: self-contained bench_iter_*.yaml
        for iter_file in sorted(fixtures_dir.glob("bench_iter_*.yaml")):
            case = self._load_iter_fixture(iter_file)
            if case:
                cases.append(case)

        return cases

    def _load_legacy(self, label_file: Path, fixtures_dir: Path) -> Optional[BenchmarkCase]:
        """Load a legacy labels+transcript pair."""
        try:
            with open(label_file) as f:
                data = yaml.safe_load(f)
        except Exception as exc:
            logger.warning("benchmark.load_legacy_failed", file=str(label_file), error=str(exc))
            return None

        transcript_path = data.get("transcript_file", "")
        if not transcript_path:
            return None

        transcript_file = fixtures_dir / transcript_path
        if not transcript_file.exists():
            logger.warning("benchmark.transcript_missing", file=str(transcript_file))
            return None

        transcript_text = transcript_file.read_text()

        decision_points = [
            DecisionPoint(
                after_turn=dp["after_turn"],
                expected_top3_hypotheses=dp.get("expected_top3_hypotheses", dp.get("expected_top3", [])),
                expected_next_step_family=dp.get("expected_next_step_family", ""),
                gold_next_step_family=dp.get("gold_next_step_family", ""),
                notes=dp.get("notes", ""),
            )
            for dp in data.get("decision_points", [])
        ]

        return BenchmarkCase(
            case_id=data["case_id"],
            title=data["title"],
            product_version=data.get("product_version", "unknown"),
            deployment_mode=data.get("deployment_mode", "standalone"),
            issue_mode=data.get("issue_mode", "tunnel_down"),
            ike_version=data.get("ike_version", "unknown"),
            true_issue_class=data["true_issue_class"],
            transcript_file=transcript_path,
            decision_points=decision_points,
            transcript_text=transcript_text,
        )

    def _load_iter_fixture(self, fixture_file: Path) -> Optional[BenchmarkCase]:
        """Load a self-contained bench_iter_*.yaml fixture."""
        try:
            with open(fixture_file) as f:
                data = yaml.safe_load(f)
        except Exception as exc:
            logger.warning("benchmark.load_iter_failed", file=str(fixture_file), error=str(exc))
            return None

        # Must have required fields
        required = ["case_id", "true_issue_class"]
        for field_name in required:
            if field_name not in data:
                logger.warning(
                    "benchmark.iter_fixture_missing_field",
                    file=str(fixture_file),
                    field=field_name,
                )
                return None

        # Extract transcript (inline)
        transcript_text = data.get("transcript", "")
        if not transcript_text or not transcript_text.strip():
            logger.warning("benchmark.iter_fixture_no_transcript", file=str(fixture_file))
            return None

        # Parse decision points
        decision_points = []
        for dp in data.get("decision_points", []):
            decision_points.append(DecisionPoint(
                after_turn=dp.get("after_turn", 1),
                expected_top3_hypotheses=dp.get("expected_top3", []),
                expected_next_step_family=dp.get("expected_next_step_family", ""),
                gold_next_step_family=dp.get("gold_next_step_family", ""),
                notes=dp.get("notes", ""),
            ))

        return BenchmarkCase(
            case_id=data["case_id"],
            title=data.get("title", data["case_id"]),
            product_version=data.get("product_version", "unknown"),
            deployment_mode=data.get("deployment_mode", "standalone"),
            issue_mode=data.get("issue_mode", "tunnel_down"),
            ike_version=data.get("ike_version", "unknown"),
            true_issue_class=data["true_issue_class"],
            transcript_file="inline",
            decision_points=decision_points,
            transcript_text=transcript_text,
        )


class BenchmarkRunner:
    """Runs benchmark cases through the ATL pipeline."""

    def __init__(self):
        from atl.ingestion.session_builder import SessionBuilder
        from atl.parsers.dispatcher import ParserDispatcher
        from atl.reasoning.preranker import Preranker

        self.builder = SessionBuilder()
        self.dispatcher = ParserDispatcher()
        self.preranker = Preranker()

    async def run_case(self, case: BenchmarkCase) -> CaseResult:
        """Run a single benchmark case and return results at each decision point."""
        logger.info("benchmark.case_start", case_id=case.case_id)

        try:
            # Build session from transcript
            built = self.builder.build(case.transcript_text)
            turns = built.turns

            # Initialize state
            from atl.state.session_state import SessionState
            state = SessionState(session_id=f"bench_{case.case_id}")
            state.triage.issue_mode = case.issue_mode
            state.triage.ike_version = case.ike_version
            # Use peer_ip from BuiltSession directly (not built.metadata which is internal)
            state.triage.peer_ip = built.peer_ip
            state.environment.product_version = case.product_version
            state.environment.deployment_mode = case.deployment_mode
            if case.product_version != "unknown":
                state.environment.environment_confidence = "high"

            dp_results = []
            decision_point_map = {dp.after_turn: dp for dp in case.decision_points}

            for i, turn in enumerate(turns, 1):
                # Parse this turn
                parse_result = self.dispatcher.dispatch(
                    command=turn.raw_command,
                    output=turn.raw_output,
                    version=case.product_version,
                )

                # Update state
                state.update_from_signals(
                    parse_result.signals,
                    command_family=None,  # family identified separately
                )
                state.current_turn = i

                # Check if this is a decision point
                if i in decision_point_map:
                    dp = decision_point_map[i]
                    dp_result = self._evaluate_decision_point(state, dp, case.true_issue_class)
                    dp_results.append(dp_result)

            return CaseResult(
                case_id=case.case_id,
                title=case.title,
                true_issue_class=case.true_issue_class,
                segmentation_turn_count=len(turns),
                decision_point_results=dp_results,
            )

        except Exception as e:
            logger.error("benchmark.case_error", case_id=case.case_id, error=str(e))
            return CaseResult(
                case_id=case.case_id,
                title=case.title,
                true_issue_class=case.true_issue_class,
                segmentation_turn_count=0,
                decision_point_results=[],
                error=str(e),
            )

    def _evaluate_decision_point(
        self,
        state: "SessionState",
        dp: DecisionPoint,
        true_issue_class: str,
    ) -> DecisionPointResult:
        """Evaluate the state at a decision point against gold labels."""
        # Run preranker (deterministic only — no LLM in benchmark for speed)
        prerank = self.preranker.rank(state)
        top_ids = [h.entry.id for h in prerank.top_n[:3]]
        top1_id = top_ids[0] if top_ids else None

        # Find recommended next step from evidence gap
        from atl.reasoning.evidence_gap import EvidenceGapAnalyzer
        gap_analyzer = EvidenceGapAnalyzer()
        gaps = gap_analyzer.analyze(
            top_hypotheses=prerank.top_n,
            commands_already_used=state.command_families_used,
            recently_recommended=state.recently_recommended,
        )

        next_step_family = gaps[0].command_family if gaps else None

        # Check validity
        invalid_command = False
        safety_class_correct = True
        if next_step_family:
            from atl.commands.registry import CommandFamilyRegistry
            family_info = CommandFamilyRegistry.get(next_step_family)
            if family_info and family_info.safety_class == "blocked_config_change":
                invalid_command = True

        return DecisionPointResult(
            after_turn=dp.after_turn,
            top3_hit=true_issue_class in top_ids,
            top1_hit=top1_id == true_issue_class,
            next_step_match=next_step_family == dp.gold_next_step_family,
            invalid_command=invalid_command,
            safety_class_correct=safety_class_correct,
            actual_top3=top_ids,
            actual_next_step_family=next_step_family,
            notes=dp.notes,
        )

    async def run_all(self, cases: list[BenchmarkCase]) -> list[CaseResult]:
        results = []
        for case in cases:
            result = await self.run_case(case)
            results.append(result)
        return results
