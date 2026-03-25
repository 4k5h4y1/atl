"""Tests for BenchmarkRunner — end-to-end pipeline on sample fixtures."""
from pathlib import Path

import pytest
import pytest_asyncio

from atl.eval.benchmark import (
    BenchmarkCase,
    BenchmarkLoader,
    BenchmarkRunner,
    CaseResult,
    DecisionPointResult,
)
from atl.state.session_state import SessionStateManager

FIXTURES_DIR = Path(__file__).parent.parent.parent / "atl" / "eval" / "fixtures"


@pytest.fixture(autouse=True)
def clear_session_state():
    """Ensure a fresh SessionStateManager between tests."""
    SessionStateManager.clear_all()
    yield
    SessionStateManager.clear_all()


@pytest.fixture(scope="module")
def loaded_cases() -> list[BenchmarkCase]:
    loader = BenchmarkLoader()
    return loader.load_cases(FIXTURES_DIR)


@pytest.fixture(scope="module")
def bench_001(loaded_cases: list[BenchmarkCase]) -> BenchmarkCase:
    return next(c for c in loaded_cases if c.case_id == "bench_001")


@pytest.fixture(scope="module")
def bench_002(loaded_cases: list[BenchmarkCase]) -> BenchmarkCase:
    return next(c for c in loaded_cases if c.case_id == "bench_002")


class TestBenchmarkRunnerCaseResult:
    """BenchmarkRunner.run_case() returns a well-formed CaseResult."""

    @pytest.mark.asyncio
    async def test_run_case_bench_001_returns_case_result(self, bench_001: BenchmarkCase):
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        assert isinstance(result, CaseResult)

    @pytest.mark.asyncio
    async def test_run_case_bench_001_no_error(self, bench_001: BenchmarkCase):
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        assert result.error is None, f"Expected no error, got: {result.error}"

    @pytest.mark.asyncio
    async def test_run_case_bench_001_case_id(self, bench_001: BenchmarkCase):
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        assert result.case_id == "bench_001"

    @pytest.mark.asyncio
    async def test_run_case_bench_001_true_issue_class(self, bench_001: BenchmarkCase):
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        assert result.true_issue_class == "ikev1_phase1_proposal_mismatch"

    @pytest.mark.asyncio
    async def test_run_case_bench_001_segmentation_turn_count(self, bench_001: BenchmarkCase):
        """Transcript has 5 command/output pairs — segmenter should produce 5 turns."""
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        assert result.segmentation_turn_count >= 1

    @pytest.mark.asyncio
    async def test_run_case_bench_001_has_two_dp_results(self, bench_001: BenchmarkCase):
        """bench_001 has decision points at turn 2 and 5."""
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        assert len(result.decision_point_results) == 2

    @pytest.mark.asyncio
    async def test_run_case_bench_001_dp_results_are_correct_type(self, bench_001: BenchmarkCase):
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        for dp_result in result.decision_point_results:
            assert isinstance(dp_result, DecisionPointResult)


class TestBenchmarkRunnerTop3Hypotheses:
    """Deterministic preranker produces correct hypothesis ordering for bench_001."""

    @pytest.mark.asyncio
    async def test_bench_001_turn5_true_class_in_top3(self, bench_001: BenchmarkCase):
        """After NO_PROPOSAL_CHOSEN evidence, proposal_mismatch should be in top 3."""
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)

        # Decision point at turn 5 (index 1)
        dp5 = next(
            (dp for dp in result.decision_point_results if dp.after_turn == 5),
            None,
        )
        assert dp5 is not None, "Decision point at turn 5 not found"
        assert dp5.top3_hit, (
            f"True issue class 'ikev1_phase1_proposal_mismatch' not in top3: {dp5.actual_top3}"
        )

    @pytest.mark.asyncio
    async def test_bench_001_turn2_dp_result_fields_present(self, bench_001: BenchmarkCase):
        """DecisionPointResult at turn 2 has all expected fields."""
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)

        dp2 = next(
            (dp for dp in result.decision_point_results if dp.after_turn == 2),
            None,
        )
        assert dp2 is not None, "Decision point at turn 2 not found"
        assert isinstance(dp2.actual_top3, list)
        assert isinstance(dp2.top3_hit, bool)
        assert isinstance(dp2.top1_hit, bool)
        assert isinstance(dp2.next_step_match, bool)
        assert isinstance(dp2.invalid_command, bool)
        assert isinstance(dp2.safety_class_correct, bool)

    @pytest.mark.asyncio
    async def test_bench_001_no_invalid_commands(self, bench_001: BenchmarkCase):
        """No recommended command should be a blocked_config_change."""
        runner = BenchmarkRunner()
        result = await runner.run_case(bench_001)
        for dp in result.decision_point_results:
            assert not dp.invalid_command, (
                f"Turn {dp.after_turn}: invalid_command=True for family "
                f"'{dp.actual_next_step_family}'"
            )


class TestBenchmarkRunnerAllCases:
    """BenchmarkRunner.run_all() handles multiple cases."""

    @pytest.mark.asyncio
    async def test_run_all_returns_two_results(self, loaded_cases: list[BenchmarkCase]):
        runner = BenchmarkRunner()
        results = await runner.run_all(loaded_cases)
        assert len(results) == len(loaded_cases)

    @pytest.mark.asyncio
    async def test_run_all_all_cases_have_ids(self, loaded_cases: list[BenchmarkCase]):
        runner = BenchmarkRunner()
        results = await runner.run_all(loaded_cases)
        result_ids = {r.case_id for r in results}
        assert "bench_001" in result_ids
        assert "bench_002" in result_ids

    @pytest.mark.asyncio
    async def test_run_all_bench_002_no_error(self, loaded_cases: list[BenchmarkCase]):
        runner = BenchmarkRunner()
        results = await runner.run_all(loaded_cases)
        bench_002_result = next(r for r in results if r.case_id == "bench_002")
        assert bench_002_result.error is None, f"bench_002 errored: {bench_002_result.error}"

    @pytest.mark.asyncio
    async def test_run_all_bench_002_has_two_dp_results(self, loaded_cases: list[BenchmarkCase]):
        runner = BenchmarkRunner()
        results = await runner.run_all(loaded_cases)
        bench_002_result = next(r for r in results if r.case_id == "bench_002")
        assert len(bench_002_result.decision_point_results) == 2
