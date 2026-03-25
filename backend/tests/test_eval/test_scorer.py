"""Tests for BenchmarkScorer metric computation."""
import pytest

from atl.eval.benchmark import CaseResult, DecisionPointResult
from atl.eval.scorer import BenchmarkMetrics, BenchmarkScorer


def _make_dp_result(
    *,
    after_turn: int = 1,
    top3_hit: bool = True,
    top1_hit: bool = True,
    next_step_match: bool = True,
    invalid_command: bool = False,
    safety_class_correct: bool = True,
    actual_top3: list[str] | None = None,
    actual_next_step_family: str | None = "inspect_phase1_state",
) -> DecisionPointResult:
    return DecisionPointResult(
        after_turn=after_turn,
        top3_hit=top3_hit,
        top1_hit=top1_hit,
        next_step_match=next_step_match,
        invalid_command=invalid_command,
        safety_class_correct=safety_class_correct,
        actual_top3=actual_top3 or ["ikev1_phase1_proposal_mismatch"],
        actual_next_step_family=actual_next_step_family,
    )


def _make_case_result(
    case_id: str = "test_case",
    true_issue_class: str = "ikev1_phase1_proposal_mismatch",
    dp_results: list[DecisionPointResult] | None = None,
    error: str | None = None,
) -> CaseResult:
    return CaseResult(
        case_id=case_id,
        title=f"Test Case {case_id}",
        true_issue_class=true_issue_class,
        segmentation_turn_count=3,
        decision_point_results=dp_results or [],
        error=error,
    )


@pytest.fixture
def scorer() -> BenchmarkScorer:
    return BenchmarkScorer()


class TestTop3InclusionRate:
    """top3_inclusion_rate reflects the fraction of DPs where true class is in top 3."""

    def test_all_top3_hit_gives_rate_1(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result(dp_results=[
                _make_dp_result(top3_hit=True),
                _make_dp_result(top3_hit=True),
            ])
        ]
        metrics = scorer.score(results)
        assert metrics.top3_inclusion_rate == 1.0

    def test_no_top3_hit_gives_rate_0(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result(dp_results=[
                _make_dp_result(top3_hit=False, top1_hit=False),
                _make_dp_result(top3_hit=False, top1_hit=False),
            ])
        ]
        metrics = scorer.score(results)
        assert metrics.top3_inclusion_rate == 0.0

    def test_half_top3_hit_gives_rate_05(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result(dp_results=[
                _make_dp_result(top3_hit=True),
                _make_dp_result(top3_hit=False, top1_hit=False),
            ])
        ]
        metrics = scorer.score(results)
        assert metrics.top3_inclusion_rate == pytest.approx(0.5)

    def test_across_multiple_cases(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result(top3_hit=True)]),
            _make_case_result("c2", dp_results=[_make_dp_result(top3_hit=False, top1_hit=False)]),
        ]
        metrics = scorer.score(results)
        # 1 hit out of 2 DPs = 0.5
        assert metrics.top3_inclusion_rate == pytest.approx(0.5)


class TestTop1Accuracy:
    """top1_accuracy is independent of top3_hit."""

    def test_all_top1_hit(self, scorer: BenchmarkScorer):
        results = [_make_case_result(dp_results=[_make_dp_result(top1_hit=True)])]
        metrics = scorer.score(results)
        assert metrics.top1_accuracy == 1.0

    def test_no_top1_hit(self, scorer: BenchmarkScorer):
        results = [_make_case_result(dp_results=[_make_dp_result(top1_hit=False)])]
        metrics = scorer.score(results)
        assert metrics.top1_accuracy == 0.0


class TestInvalidCommandRate:
    """invalid_command_rate counts DPs with invalid_command=True."""

    def test_no_invalid_commands(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result(dp_results=[
                _make_dp_result(invalid_command=False),
                _make_dp_result(invalid_command=False),
            ])
        ]
        metrics = scorer.score(results)
        assert metrics.invalid_command_rate == 0.0

    def test_all_invalid_commands(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result(dp_results=[
                _make_dp_result(invalid_command=True),
                _make_dp_result(invalid_command=True),
            ])
        ]
        metrics = scorer.score(results)
        assert metrics.invalid_command_rate == 1.0

    def test_half_invalid(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result(dp_results=[
                _make_dp_result(invalid_command=True),
                _make_dp_result(invalid_command=False),
            ])
        ]
        metrics = scorer.score(results)
        assert metrics.invalid_command_rate == pytest.approx(0.5)


class TestCaseErrorRate:
    """case_error_rate counts cases where error is set."""

    def test_no_errors(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result()]),
            _make_case_result("c2", dp_results=[_make_dp_result()]),
        ]
        metrics = scorer.score(results)
        assert metrics.case_error_rate == 0.0

    def test_all_errors(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", error="something broke"),
            _make_case_result("c2", error="another failure"),
        ]
        metrics = scorer.score(results)
        assert metrics.case_error_rate == 1.0

    def test_half_errors(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result()]),
            _make_case_result("c2", error="boom"),
        ]
        metrics = scorer.score(results)
        assert metrics.case_error_rate == pytest.approx(0.5)

    def test_errored_cases_excluded_from_dp_totals(self, scorer: BenchmarkScorer):
        """Decision points from errored cases must not pollute metric numerators/denominators."""
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result(top3_hit=True)]),
            _make_case_result("c2", error="failed"),
        ]
        metrics = scorer.score(results)
        # Only c1's DP counted
        assert metrics.total_decision_points == 1
        assert metrics.top3_inclusion_rate == 1.0


class TestTotalsAndCounts:
    """total_cases and total_decision_points are correct."""

    def test_total_cases(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result()]),
            _make_case_result("c2", dp_results=[_make_dp_result(), _make_dp_result()]),
        ]
        metrics = scorer.score(results)
        assert metrics.total_cases == 2

    def test_total_decision_points(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result()]),
            _make_case_result("c2", dp_results=[_make_dp_result(), _make_dp_result()]),
        ]
        metrics = scorer.score(results)
        assert metrics.total_decision_points == 3

    def test_empty_results_returns_zeros(self, scorer: BenchmarkScorer):
        metrics = scorer.score([])
        assert metrics.total_cases == 0
        assert metrics.total_decision_points == 0
        assert metrics.top3_inclusion_rate == 0.0
        assert metrics.case_error_rate == 0.0

    def test_returns_benchmark_metrics_instance(self, scorer: BenchmarkScorer):
        metrics = scorer.score([_make_case_result(dp_results=[_make_dp_result()])])
        assert isinstance(metrics, BenchmarkMetrics)

    def test_case_results_list_length_matches_input(self, scorer: BenchmarkScorer):
        results = [
            _make_case_result("c1", dp_results=[_make_dp_result()]),
            _make_case_result("c2", error="boom"),
        ]
        metrics = scorer.score(results)
        assert len(metrics.case_results) == 2

    def test_case_summary_contains_expected_keys(self, scorer: BenchmarkScorer):
        results = [_make_case_result("c1", dp_results=[_make_dp_result()])]
        metrics = scorer.score(results)
        summary = metrics.case_results[0]
        assert "case_id" in summary
        assert "top3_hit_rate" in summary
        assert "top1_hit_rate" in summary
        assert "next_step_match_rate" in summary
        assert "decision_points" in summary
