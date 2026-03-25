"""Tests for BenchmarkLoader — fixture loading and case parsing."""
from pathlib import Path

import pytest

from atl.eval.benchmark import BenchmarkCase, BenchmarkLoader, DecisionPoint

FIXTURES_DIR = Path(__file__).parent.parent.parent / "atl" / "eval" / "fixtures"


@pytest.fixture(scope="module")
def loader() -> BenchmarkLoader:
    return BenchmarkLoader()


@pytest.fixture(scope="module")
def cases(loader: BenchmarkLoader) -> list[BenchmarkCase]:
    return loader.load_cases(FIXTURES_DIR)


class TestBenchmarkLoader:
    """BenchmarkLoader correctly discovers and parses fixture files."""

    def test_loads_at_least_two_cases(self, cases: list[BenchmarkCase]):
        # Now includes both legacy *_labels.yaml and self-contained bench_iter_*.yaml
        assert len(cases) >= 2

    def test_loads_legacy_cases(self, cases: list[BenchmarkCase]):
        legacy_ids = {c.case_id for c in cases}
        assert "bench_001" in legacy_ids
        assert "bench_002" in legacy_ids

    def test_loads_iter_fixture_cases(self, cases: list[BenchmarkCase]):
        iter_ids = {c.case_id for c in cases}
        assert "iter_001_ikev1_phase1_proposal_mismatch" in iter_ids

    def test_cases_sorted_by_filename(self, cases: list[BenchmarkCase]):
        ids = [c.case_id for c in cases]
        assert ids == sorted(ids)

    def test_missing_transcript_is_skipped(self, loader: BenchmarkLoader, tmp_path: Path):
        """A label file whose transcript is absent should be silently skipped."""
        label = tmp_path / "orphan_labels.yaml"
        label.write_text(
            "case_id: orphan\n"
            "title: Orphan\n"
            "product_version: R81.10\n"
            "deployment_mode: standalone\n"
            "issue_mode: tunnel_down\n"
            "ike_version: ikev1\n"
            "true_issue_class: some_class\n"
            "transcript_file: does_not_exist.txt\n"
            "decision_points: []\n"
        )
        loaded = loader.load_cases(tmp_path)
        assert loaded == []


class TestBenchmarkCaseFields:
    """BenchmarkCase top-level scalar fields are populated correctly."""

    def test_bench_001_fields(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_001")
        assert c.title == "IKEv1 Phase 1 Proposal Mismatch — R81.10 Distributed"
        assert c.product_version == "R81.10"
        assert c.deployment_mode == "distributed"
        assert c.issue_mode == "tunnel_down"
        assert c.ike_version == "ikev1"
        assert c.true_issue_class == "ikev1_phase1_proposal_mismatch"
        assert c.transcript_file == "bench_001_transcript.txt"

    def test_bench_002_fields(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_002")
        assert c.product_version == "R81.10"
        assert c.deployment_mode == "standalone"
        assert c.true_issue_class == "ikev1_phase1_psk_mismatch"

    def test_transcript_text_non_empty(self, cases: list[BenchmarkCase]):
        for c in cases:
            assert len(c.transcript_text) > 0, f"{c.case_id} has empty transcript_text"

    def test_transcript_text_contains_expected_content(self, cases: list[BenchmarkCase]):
        c001 = next(c for c in cases if c.case_id == "bench_001")
        assert "NO_PROPOSAL_CHOSEN" in c001.transcript_text
        assert "10.1.1.1" in c001.transcript_text

        c002 = next(c for c in cases if c.case_id == "bench_002")
        assert "AUTHENTICATION_FAILED" in c002.transcript_text
        assert "192.168.50.1" in c002.transcript_text


class TestDecisionPointsParsed:
    """DecisionPoint objects are parsed from YAML correctly."""

    def test_bench_001_has_two_decision_points(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_001")
        assert len(c.decision_points) == 2

    def test_bench_002_has_two_decision_points(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_002")
        assert len(c.decision_points) == 2

    def test_bench_001_first_dp_after_turn(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_001")
        assert c.decision_points[0].after_turn == 2

    def test_bench_001_second_dp_after_turn(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_001")
        assert c.decision_points[1].after_turn == 5

    def test_bench_001_dp_expected_hypotheses(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_001")
        dp = c.decision_points[0]
        assert "ikev1_phase1_proposal_mismatch" in dp.expected_top3_hypotheses
        assert len(dp.expected_top3_hypotheses) == 3

    def test_bench_001_dp_gold_next_step(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_001")
        assert c.decision_points[0].gold_next_step_family == "inspect_phase1_state"
        assert c.decision_points[1].gold_next_step_family == "collect_ike_debug"

    def test_bench_002_dp_gold_next_step(self, cases: list[BenchmarkCase]):
        c = next(c for c in cases if c.case_id == "bench_002")
        assert c.decision_points[0].gold_next_step_family == "inspect_phase1_state"
        assert c.decision_points[1].gold_next_step_family == "collect_ike_debug"

    def test_decision_points_are_dataclass_instances(self, cases: list[BenchmarkCase]):
        for c in cases:
            for dp in c.decision_points:
                assert isinstance(dp, DecisionPoint)

    def test_dp_notes_are_strings(self, cases: list[BenchmarkCase]):
        for c in cases:
            for dp in c.decision_points:
                assert isinstance(dp.notes, str)


class TestIterFixtureLoading:
    """Tests for the self-contained bench_iter_*.yaml fixture format (Iteration 5)."""

    def test_iter_001_loaded_correctly(self, cases: list[BenchmarkCase]):
        c = next((c for c in cases if c.case_id == "iter_001_ikev1_phase1_proposal_mismatch"), None)
        assert c is not None, "iter_001 fixture not loaded"
        assert c.true_issue_class == "ikev1_phase1_proposal_mismatch"
        assert c.product_version == "R81.10"
        assert c.ike_version == "ikev1"
        assert c.issue_mode == "tunnel_down"

    def test_iter_001_has_transcript(self, cases: list[BenchmarkCase]):
        c = next((c for c in cases if c.case_id == "iter_001_ikev1_phase1_proposal_mismatch"), None)
        assert c is not None
        assert len(c.transcript_text.strip()) > 0, "iter_001 transcript should not be empty"

    def test_iter_002_loaded_correctly(self, cases: list[BenchmarkCase]):
        c = next((c for c in cases if c.case_id == "iter_002_raw_log_drop"), None)
        assert c is not None, "iter_002 fixture not loaded"
        assert c.true_issue_class == "ikev1_phase1_proposal_mismatch"

    def test_iter_004_loaded_correctly(self, cases: list[BenchmarkCase]):
        c = next((c for c in cases if c.case_id == "iter_004_phase2_pfs_mismatch"), None)
        assert c is not None, "iter_004 fixture not loaded"
        assert c.true_issue_class == "ikev1_phase2_pfs_mismatch"
        assert c.ike_version == "ikev1"

    def test_iter_fixture_transcript_file_is_inline(self, cases: list[BenchmarkCase]):
        iter_cases = [c for c in cases if c.case_id.startswith("iter_")]
        for c in iter_cases:
            assert c.transcript_file == "inline", (
                f"{c.case_id} should have transcript_file='inline', got '{c.transcript_file}'"
            )

    def test_iter_fixture_decision_points_parsed(self, cases: list[BenchmarkCase]):
        c = next((c for c in cases if c.case_id == "iter_001_ikev1_phase1_proposal_mismatch"), None)
        assert c is not None
        assert len(c.decision_points) >= 1, "iter_001 should have at least one decision point"
        for dp in c.decision_points:
            assert isinstance(dp, DecisionPoint)
            assert isinstance(dp.expected_top3_hypotheses, list)


class TestBenchmarkRunnerIntegration:
    """Integration tests: run the full benchmark pipeline against real fixtures."""

    @pytest.mark.asyncio
    async def test_runner_executes_without_error(self, cases: list[BenchmarkCase]):
        """BenchmarkRunner must complete all cases without crashing."""
        from atl.eval.benchmark import BenchmarkRunner  # noqa: F401
        runner = BenchmarkRunner()
        # Run only iter cases (legacy cases have complex transcripts, iter cases are shorter)
        iter_cases = [c for c in cases if c.case_id.startswith("iter_")]
        if not iter_cases:
            pytest.skip("No iter_ cases found")
        results = await runner.run_all(iter_cases)
        assert len(results) == len(iter_cases)
        for result in results:
            # No case should hard-error (error means pipeline crash, not wrong hypothesis)
            assert result.error is None, (
                f"Case {result.case_id} errored: {result.error}"
            )

    @pytest.mark.asyncio
    async def test_runner_scores_proposal_mismatch_correctly(self, cases: list[BenchmarkCase]):
        """
        The benchmark runner should rank ikev1_phase1_proposal_mismatch in top 3
        for the iter_001 case, which has NO_PROPOSAL_CHOSEN in the transcript.
        """
        from atl.eval.benchmark import BenchmarkRunner

        iter_001 = next((c for c in cases if c.case_id == "iter_001_ikev1_phase1_proposal_mismatch"), None)
        if not iter_001:
            pytest.skip("iter_001 fixture not found")

        runner = BenchmarkRunner()
        result = await runner.run_case(iter_001)

        assert result.error is None, f"iter_001 errored: {result.error}"

        # If there are decision points, at least one should have top3_hit=True
        if result.decision_point_results:
            any_top3 = any(dp.top3_hit for dp in result.decision_point_results)
            assert any_top3, (
                "Expected ikev1_phase1_proposal_mismatch in top 3 for iter_001. "
                f"Actual results: {[(dp.after_turn, dp.actual_top3) for dp in result.decision_point_results]}"
            )

    @pytest.mark.asyncio
    async def test_scorer_computes_metrics(self, cases: list[BenchmarkCase]):
        """BenchmarkScorer must produce valid metrics from runner results."""
        from atl.eval.benchmark import BenchmarkRunner
        from atl.eval.scorer import BenchmarkScorer

        iter_cases = [c for c in cases if c.case_id.startswith("iter_")]
        if not iter_cases:
            pytest.skip("No iter_ cases found")

        runner = BenchmarkRunner()
        results = await runner.run_all(iter_cases)

        scorer = BenchmarkScorer()
        metrics = scorer.score(results)

        assert metrics.total_cases == len(iter_cases)
        assert 0.0 <= metrics.top3_inclusion_rate <= 1.0
        assert 0.0 <= metrics.top1_accuracy <= 1.0
        assert 0.0 <= metrics.invalid_command_rate <= 1.0
        assert metrics.invalid_command_rate == 0.0, (
            "CRITICAL: invalid_command_rate must be 0.0 — policy is blocking dangerous commands"
        )
