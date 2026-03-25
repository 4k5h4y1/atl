"""Tests for the deterministic Preranker."""

import pytest

from atl.reasoning.preranker import Preranker, PreRankResult
from atl.state.evidence_tracker import HypothesisScore
from atl.state.session_state import SessionState, SessionStateManager


@pytest.fixture(autouse=True)
def clear_session_state():
    """Ensure a fresh SessionStateManager between tests."""
    SessionStateManager.clear_all()
    yield
    SessionStateManager.clear_all()


@pytest.fixture
def preranker() -> Preranker:
    return Preranker()


def make_state(
    session_id: str = "test-session",
    issue_mode: str | None = None,
    ike_version: str | None = None,
    signals: dict | None = None,
) -> SessionState:
    state = SessionStateManager.get_or_create(session_id)
    state.triage.issue_mode = issue_mode
    state.triage.ike_version = ike_version
    if signals:
        for name, value in signals.items():
            state.observed_signals[name] = {
                "value": value,
                "confidence": "high",
                "extractor": "test",
            }
    return state


class TestPrerankerIssueMode:
    """Preranker correctly filters by issue_mode."""

    def test_returns_entries_when_issue_mode_matches(self, preranker: Preranker):
        """Entries matching the session's issue_mode should be returned."""
        state = make_state(issue_mode="tunnel_down")
        result = preranker.rank(state)

        assert isinstance(result, PreRankResult)
        assert len(result.scored_hypotheses) > 0

        # All returned entries must match the issue_mode
        for hyp in result.scored_hypotheses:
            assert hyp.entry.issue_mode == "tunnel_down", (
                f"Entry {hyp.entry.id} has issue_mode={hyp.entry.issue_mode!r}, "
                "expected 'tunnel_down'"
            )

    def test_returns_entries_when_issue_mode_is_traffic_failure(self, preranker: Preranker):
        """Entries matching traffic_failure should be returned."""
        state = make_state(issue_mode="traffic_failure")
        result = preranker.rank(state)

        for hyp in result.scored_hypotheses:
            assert hyp.entry.issue_mode == "traffic_failure"

    def test_issue_mode_none_returns_all_eligible_entries(self, preranker: Preranker):
        """When issue_mode is None (unknown), entries should not be filtered by mode."""
        state = make_state(issue_mode=None)
        result = preranker.rank(state)

        # Without an issue_mode filter, we expect more candidates
        assert len(result.scored_hypotheses) > 0


class TestPrerankerEmptySignals:
    """Preranker behaviour with no observed signals."""

    def test_empty_signals_still_returns_candidates(self, preranker: Preranker):
        """With no signals, matched entries should still be returned (score=0)."""
        state = make_state(issue_mode="tunnel_down", signals=None)
        result = preranker.rank(state)

        assert len(result.scored_hypotheses) > 0

    def test_empty_signals_produce_zero_scores(self, preranker: Preranker):
        """With no observed signals, every entry should score 0.0."""
        state = make_state(issue_mode="tunnel_down")
        result = preranker.rank(state)

        for hyp in result.scored_hypotheses:
            assert hyp.score == 0.0, (
                f"Expected score 0.0 for {hyp.entry.id} with no signals, got {hyp.score}"
            )

    def test_context_dict_is_populated(self, preranker: Preranker):
        """PreRankResult.context_dict must contain relevant context keys."""
        state = make_state(issue_mode="tunnel_down")
        result = preranker.rank(state)

        assert "issue_mode" in result.context_dict
        assert result.context_dict["issue_mode"] == "tunnel_down"


class TestPrerankerTopN:
    """Preranker caps results at MAX_CANDIDATES."""

    def test_top_n_capped_at_max(self, preranker: Preranker):
        """top_n must never exceed MAX_CANDIDATES (default 5)."""
        # Use no issue_mode filter to get maximum candidates
        state = make_state(issue_mode=None)
        result = preranker.rank(state)

        assert len(result.top_n) <= Preranker.MAX_CANDIDATES, (
            f"top_n has {len(result.top_n)} entries, expected <= {Preranker.MAX_CANDIDATES}"
        )

    def test_top_n_is_subset_of_scored(self, preranker: Preranker):
        """top_n must be the leading slice of scored_hypotheses."""
        state = make_state(issue_mode=None)
        result = preranker.rank(state)

        expected_top = result.scored_hypotheses[: Preranker.MAX_CANDIDATES]
        assert result.top_n == expected_top

    def test_scored_hypotheses_ordered_descending(self, preranker: Preranker):
        """scored_hypotheses must be ordered by score descending."""
        state = make_state(
            issue_mode="tunnel_down",
            signals={
                "ike.proposal_mismatch_detected": "true",
                "debug.no_proposal_chosen": "true",
            },
        )
        result = preranker.rank(state)

        scores = [h.score for h in result.scored_hypotheses]
        assert scores == sorted(scores, reverse=True), (
            f"Scores not in descending order: {scores}"
        )

    def test_strong_signals_rank_matching_entry_first(self, preranker: Preranker):
        """Strong signals for a specific entry should push it to the top."""
        state = make_state(
            issue_mode="tunnel_down",
            signals={
                "ike.proposal_mismatch_detected": "true",
                "debug.no_proposal_chosen": "true",
            },
        )
        result = preranker.rank(state)

        assert len(result.top_n) > 0
        top = result.top_n[0]
        assert top.entry.id == "ikev1_phase1_proposal_mismatch", (
            f"Expected proposal_mismatch entry at top, got {top.entry.id}"
        )

    def test_signal_values_dict_matches_state(self, preranker: Preranker):
        """PreRankResult.signal_values must reflect the state's observed signals."""
        signals = {"ike.proposal_mismatch_detected": "true"}
        state = make_state(issue_mode="tunnel_down", signals=signals)
        result = preranker.rank(state)

        assert result.signal_values.get("ike.proposal_mismatch_detected") == "true"

    def test_top_n_instances_are_hypothesis_scores(self, preranker: Preranker):
        """top_n entries must be HypothesisScore instances."""
        state = make_state(issue_mode="tunnel_down")
        result = preranker.rank(state)

        for hyp in result.top_n:
            assert isinstance(hyp, HypothesisScore)
