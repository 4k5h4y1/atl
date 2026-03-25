"""Tests for EvidenceTracker — hypothesis scoring and confidence bands."""

import pytest
from atl.knowledge.structured.loader import KnowledgeLoader, TroubleshootingEntry
from atl.state.evidence_tracker import EvidenceTracker, HypothesisScore


@pytest.fixture
def tracker():
    return EvidenceTracker()


@pytest.fixture
def all_entries():
    return KnowledgeLoader().load_all()


@pytest.fixture
def proposal_mismatch_entry(all_entries):
    return next(e for e in all_entries if e.id == "ikev1_phase1_proposal_mismatch")


@pytest.fixture
def psk_mismatch_entry(all_entries):
    return next(e for e in all_entries if e.id == "ikev1_phase1_psk_mismatch")


@pytest.fixture
def phase2_proposal_entry(all_entries):
    return next(e for e in all_entries if e.id == "ikev1_phase2_proposal_mismatch")


class TestEvidenceTrackerScoring:
    """Tests for hypothesis scoring logic."""

    def test_score_increases_with_strong_supporting_signal(
        self, tracker, proposal_mismatch_entry
    ):
        """A strong supporting signal should add 3.0 to the score."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        assert len(scores) == 1
        assert scores[0].score >= 3.0, (
            f"Expected score >= 3.0 with one strong supporting signal, got {scores[0].score}"
        )

    def test_proposal_mismatch_scores_high_with_two_strong_signals(
        self, tracker, proposal_mismatch_entry
    ):
        """Proposal mismatch should score high when both strong supporting signals are present."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "debug.no_proposal_chosen": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        assert len(scores) == 1
        score = scores[0].score
        # Two strong signals = 3.0 + 3.0 = 6.0
        assert score >= 6.0, f"Expected score >= 6.0 with two strong signals, got {score}"

    def test_contradicting_signal_reduces_score(self, tracker, proposal_mismatch_entry):
        """A strong contradicting signal should subtract 6.0 from the score."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "ike.phase1_sa_present": {"value": "true", "confidence": "high"},  # contradicts
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        assert len(scores) == 1
        score = scores[0].score
        # Supporting: +3.0 (proposal_mismatch_detected is strong)
        # Contradicting: -6.0 (phase1_sa_present is strong, penalty=3.0*2)
        # Net: -3.0 (but proposal_mismatch_detected is also in supporting as moderate, let's verify)
        # phase1_sa_present in supporting: moderate (+1.5), but value=true should support it
        # phase1_sa_present in contradicting: strong (-6.0 because value=true contradicts)
        assert score < 3.0, (
            f"Score should be reduced by contradicting signal, but got {score}"
        )

    def test_score_is_zero_with_no_matching_signals(
        self, tracker, proposal_mismatch_entry
    ):
        """With no observed signals, score should be 0."""
        observed: dict[str, dict] = {}
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        assert len(scores) == 1
        assert scores[0].score == 0.0

    def test_moderate_signal_adds_1_5_to_score(self, tracker, psk_mismatch_entry):
        """A moderate supporting signal should add 1.5 to the score."""
        # ike.auth_method is a moderate supporting signal for psk_mismatch,
        # and is not in its contradicting signals list.
        observed = {
            "ike.auth_method": {"value": "psk", "confidence": "medium"},
        }
        scores = tracker.score_hypotheses([psk_mismatch_entry], observed)
        assert len(scores) == 1
        assert scores[0].score == pytest.approx(1.5), (
            f"Expected 1.5 for one moderate signal, got {scores[0].score}"
        )

    def test_supporting_signals_list_populated_correctly(
        self, tracker, proposal_mismatch_entry
    ):
        """Supporting signals list in HypothesisScore should contain matched signals."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "debug.no_proposal_chosen": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        scored = scores[0]
        supporting_names = {s["signal_name"] for s in scored.supporting_signals}
        assert "ike.proposal_mismatch_detected" in supporting_names
        assert "debug.no_proposal_chosen" in supporting_names

    def test_contradicting_signals_list_populated_correctly(
        self, tracker, proposal_mismatch_entry
    ):
        """Contradicting signals list should contain matched contradicting signals."""
        observed = {
            "ike.phase1_sa_present": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        scored = scores[0]
        contradicting_names = {s["signal_name"] for s in scored.contradicting_signals}
        assert "ike.phase1_sa_present" in contradicting_names

    def test_entries_sorted_by_score_descending(self, tracker, all_entries):
        """Scored entries must be returned in descending score order."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "debug.no_proposal_chosen": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses(all_entries, observed)
        for i in range(len(scores) - 1):
            assert scores[i].score >= scores[i + 1].score, (
                f"Entries not sorted: scores[{i}].score={scores[i].score} < "
                f"scores[{i+1}].score={scores[i+1].score}"
            )

    def test_proposal_mismatch_ranks_highest_with_its_signals(
        self, tracker, all_entries
    ):
        """With proposal mismatch signals active, that entry should rank first."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "debug.no_proposal_chosen": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses(all_entries, observed)
        top_entry = scores[0]
        assert top_entry.entry.id == "ikev1_phase1_proposal_mismatch", (
            f"Expected proposal_mismatch as top entry, got '{top_entry.entry.id}'"
        )


class TestEvidenceTrackerConfidenceBands:
    """Tests for confidence band assignment logic."""

    def test_high_confidence_assigned_when_score_gte_5_and_no_contradictions(
        self, tracker, proposal_mismatch_entry
    ):
        """Score >= 5.0 with no contradicting signals → confidence=high."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "debug.no_proposal_chosen": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        # Score = 3.0 + 3.0 = 6.0, no contradictions
        assert scores[0].confidence_band == "high", (
            f"Expected confidence=high with score={scores[0].score} and no contradictions, "
            f"got '{scores[0].confidence_band}'"
        )

    def test_medium_confidence_assigned_when_score_gte_2(
        self, tracker, psk_mismatch_entry
    ):
        """Score >= 2.0 → confidence=medium (unless >= 5.0 with no contradictions)."""
        observed = {
            # ike.auth_failure_detected: strong = 3.0
            # ike.auth_method: moderate = 1.5
            # Total = 4.5 — above 2.0 but below 5.0 → medium
            "ike.auth_failure_detected": {"value": "true", "confidence": "high"},
            "ike.auth_method": {"value": "psk", "confidence": "medium"},
        }
        scores = tracker.score_hypotheses([psk_mismatch_entry], observed)
        score = scores[0].score
        assert score >= 2.0, f"Expected score >= 2.0, got {score}"
        assert score < 5.0, f"Expected score < 5.0 for medium band test, got {score}"
        assert scores[0].confidence_band == "medium", (
            f"Expected confidence=medium with score={score}, got '{scores[0].confidence_band}'"
        )

    def test_low_confidence_assigned_when_score_below_2(
        self, tracker, proposal_mismatch_entry
    ):
        """Score < 2.0 → confidence=low."""
        observed = {
            "ike.phase1_round_reached": {"value": "1", "confidence": "medium"},
            # moderate = 1.5 → score = 1.5 < 2.0
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        score = scores[0].score
        assert score < 2.0, f"Expected score < 2.0, got {score}"
        assert scores[0].confidence_band == "low", (
            f"Expected confidence=low with score={score}, got '{scores[0].confidence_band}'"
        )

    def test_high_score_with_contradictions_downgrades_to_medium(
        self, tracker, proposal_mismatch_entry
    ):
        """Score >= 5.0 but with contradicting signals → confidence=medium (not high)."""
        observed = {
            "ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"},
            "debug.no_proposal_chosen": {"value": "true", "confidence": "high"},
            # Score = 6.0, but add a contradicting signal
            "ike.phase1_sa_present": {"value": "true", "confidence": "high"},  # contradicts
        }
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        # Has contradicting signals → cannot be "high"
        assert scores[0].confidence_band != "high", (
            "Confidence should not be 'high' when contradicting signals are present"
        )

    def test_zero_score_gives_low_confidence(self, tracker, proposal_mismatch_entry):
        """Zero score → low confidence."""
        observed: dict[str, dict] = {}
        scores = tracker.score_hypotheses([proposal_mismatch_entry], observed)
        assert scores[0].confidence_band == "low"

    def test_hypothesis_score_is_dataclass(self, tracker, proposal_mismatch_entry):
        """Return type must be HypothesisScore instances."""
        scores = tracker.score_hypotheses([proposal_mismatch_entry], {})
        assert len(scores) == 1
        assert isinstance(scores[0], HypothesisScore)
        assert isinstance(scores[0].entry, TroubleshootingEntry)
        assert isinstance(scores[0].supporting_signals, list)
        assert isinstance(scores[0].contradicting_signals, list)
        assert isinstance(scores[0].score, float)
        assert isinstance(scores[0].confidence_band, str)


class TestEvidenceTrackerMultipleEntries:
    """Tests for scoring behavior across multiple entries."""

    def test_authentication_signals_score_psk_and_cert_higher_than_proposal(
        self, tracker, all_entries
    ):
        """Auth failure signals should make PSK/cert entries rank above proposal entries."""
        observed = {
            "ike.auth_failure_detected": {"value": "true", "confidence": "high"},
            "debug.auth_failed": {"value": "true", "confidence": "high"},
        }
        scores = tracker.score_hypotheses(all_entries, observed)
        top_ids = [s.entry.id for s in scores[:4]]
        # PSK and cert auth entries should be in the top results
        auth_entries = {"ikev1_phase1_psk_mismatch", "ikev1_phase1_cert_auth_failure", "ikev2_auth_failure"}
        top_ids_set = set(top_ids)
        overlap = auth_entries & top_ids_set
        assert len(overlap) >= 2, (
            f"Expected auth entries in top results, got top IDs: {top_ids}"
        )

    def test_empty_entries_list_returns_empty(self, tracker):
        """Empty entry list should return empty scored list."""
        scores = tracker.score_hypotheses([], {"ike.proposal_mismatch_detected": {"value": "true", "confidence": "high"}})
        assert scores == []

    def test_strength_scores_constants(self, tracker):
        """Verify the strength score constants are correct."""
        assert tracker.STRENGTH_SCORES["strong"] == 3.0
        assert tracker.STRENGTH_SCORES["moderate"] == 1.5
        assert tracker.STRENGTH_SCORES["weak"] == 0.5
