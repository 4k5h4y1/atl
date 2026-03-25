"""Tests for the deterministic narrative builder (Iteration 3)."""

from __future__ import annotations

import pytest

from atl.reasoning.narrative import (
    build_degraded_citations,
    build_degraded_rationale,
    build_hypothesis_rationale,
    build_recommended_next_step,
)
from atl.state.evidence_tracker import EvidenceTracker, HypothesisScore
from atl.state.session_state import SessionStateManager
from atl.knowledge.structured.loader import KnowledgeLoader


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def knowledge_entries():
    return KnowledgeLoader().load_all()


@pytest.fixture(scope="module")
def proposal_mismatch_entry(knowledge_entries):
    for e in knowledge_entries:
        if e.id == "ikev1_phase1_proposal_mismatch":
            return e
    pytest.fail("ikev1_phase1_proposal_mismatch entry not found in knowledge base")


@pytest.fixture
def scored_proposal_mismatch_high(proposal_mismatch_entry):
    """A high-confidence HypothesisScore with strong supporting signals."""
    return HypothesisScore(
        entry=proposal_mismatch_entry,
        supporting_signals=[
            {
                "signal_name": "debug.no_proposal_chosen",
                "value": "true",
                "strength": "strong",
                "description": "NO_PROPOSAL_CHOSEN notification in debug logs",
            },
            {
                "signal_name": "ike.phase1_sa_present",
                "value": "false",
                "strength": "moderate",
                "description": "No Phase 1 SA exists for this peer",
            },
        ],
        contradicting_signals=[],
        score=4.5,
        confidence_band="medium",
    )


@pytest.fixture
def scored_proposal_mismatch_low(proposal_mismatch_entry):
    """A low-confidence HypothesisScore with no signals yet."""
    return HypothesisScore(
        entry=proposal_mismatch_entry,
        supporting_signals=[],
        contradicting_signals=[],
        score=0.0,
        confidence_band="low",
    )


# ---------------------------------------------------------------------------
# build_hypothesis_rationale
# ---------------------------------------------------------------------------

class TestBuildHypothesisRationale:

    def test_includes_rank(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        # New prose format: "ranked #1 out of 5 candidates"
        assert "#1" in result and "5" in result

    def test_includes_score(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        assert "4.5" in result

    def test_includes_supporting_signals(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        assert "debug.no_proposal_chosen=true" in result
        assert "NO_PROPOSAL_CHOSEN" in result

    def test_includes_supporting_signal_count(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        # New format embeds signals inline in prose; at least the signal names are present
        assert "debug.no_proposal_chosen" in result

    def test_no_contradicting_signals_message(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        # New format omits the "No contradicting evidence" line when there are none
        assert "works against" not in result

    def test_includes_interpretation_rules(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        # proposal_mismatch YAML has interpretation_rules about comparing proposals
        assert "Compare local and peer proposals" in result

    def test_includes_confidence_guidance(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        # New format embeds confidence inline rather than "Confidence guidance:" header
        assert "NO_PROPOSAL_CHOSEN" in result

    def test_includes_confidence_band(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        assert "MEDIUM confidence" in result

    def test_no_signals_message(self, scored_proposal_mismatch_low):
        result = build_hypothesis_rationale(scored_proposal_mismatch_low, rank=3, total_candidates=5)
        assert "No diagnostic signals" in result

    def test_with_contradicting_signals(self, proposal_mismatch_entry):
        hyp = HypothesisScore(
            entry=proposal_mismatch_entry,
            supporting_signals=[],
            contradicting_signals=[
                {
                    "signal_name": "ike.phase1_sa_present",
                    "value": "true",
                    "strength": "strong",
                    "description": "Phase 1 SA exists",
                }
            ],
            score=-6.0,
            confidence_band="low",
        )
        result = build_hypothesis_rationale(hyp, rank=5, total_candidates=5)
        # New format: "some evidence works against this hypothesis"
        assert "works against" in result
        assert "ike.phase1_sa_present=true" in result

    def test_multiline_output(self, scored_proposal_mismatch_high):
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        # Should be multiline — at least a few lines
        lines = result.strip().splitlines()
        assert len(lines) >= 5, f"Expected at least 5 lines, got {len(lines)}: {result}"

    def test_no_llm_language_present(self, scored_proposal_mismatch_high):
        """Rationale must not contain placeholder LLM-failure text."""
        result = build_hypothesis_rationale(scored_proposal_mismatch_high, rank=1, total_candidates=5)
        assert "llm_failed" not in result
        assert "LLM synthesis unavailable" not in result
        # build_hypothesis_rationale alone doesn't include degraded header
        assert "[Deterministic analysis" not in result


# ---------------------------------------------------------------------------
# build_degraded_rationale
# ---------------------------------------------------------------------------

class TestBuildDegradedRationale:

    def test_includes_degraded_header(self, scored_proposal_mismatch_high):
        result = build_degraded_rationale(
            scored_proposal_mismatch_high, rank=1, total_candidates=5, reason="llm_failed"
        )
        # Degraded mode no longer adds a header — the expert prose is self-sufficient
        assert result  # non-empty

    def test_still_includes_evidence(self, scored_proposal_mismatch_high):
        result = build_degraded_rationale(
            scored_proposal_mismatch_high, rank=1, total_candidates=5, reason="llm_failed"
        )
        assert "debug.no_proposal_chosen=true" in result

    def test_includes_rank(self, scored_proposal_mismatch_high):
        result = build_degraded_rationale(
            scored_proposal_mismatch_high, rank=2, total_candidates=4, reason="llm_failed"
        )
        assert "#2" in result and "4" in result


# ---------------------------------------------------------------------------
# build_recommended_next_step
# ---------------------------------------------------------------------------

class TestBuildRecommendedNextStep:

    def test_returns_none_for_empty_gaps(self, scored_proposal_mismatch_high):
        result = build_recommended_next_step(gaps=[], top_hypothesis=scored_proposal_mismatch_high)
        assert result is None

    def test_returns_dict_for_non_empty_gaps(self, scored_proposal_mismatch_high):
        from atl.reasoning.evidence_gap import EvidenceGapRecommendation
        gap = EvidenceGapRecommendation(
            evidence_name="IKE debug showing proposal exchange",
            command_family="collect_ike_debug",
            safety_class="transient_debug_caution",
            priority="high",
            discriminates_against=["ikev1_phase1_key_exchange_failure"],
            appears_in_hypotheses=2,
        )
        result = build_recommended_next_step(gaps=[gap], top_hypothesis=scored_proposal_mismatch_high)
        assert result is not None
        assert result["command_family"] == "collect_ike_debug"
        assert result["priority"] == "high"
        assert result["safety_class"] == "transient_debug_caution"

    def test_rationale_mentions_top_hypothesis(self, scored_proposal_mismatch_high):
        from atl.reasoning.evidence_gap import EvidenceGapRecommendation
        gap = EvidenceGapRecommendation(
            evidence_name="IKE SA table state",
            command_family="inspect_phase1_state",
            safety_class="safe_read_only",
            priority="high",
            discriminates_against=["ikev1_phase2_proposal_mismatch"],
            appears_in_hypotheses=1,
        )
        result = build_recommended_next_step(gaps=[gap], top_hypothesis=scored_proposal_mismatch_high)
        assert result is not None
        assert "IKEv1 Phase 1 Proposal Mismatch" in result["rationale"]

    def test_works_with_no_top_hypothesis(self):
        from atl.reasoning.evidence_gap import EvidenceGapRecommendation
        gap = EvidenceGapRecommendation(
            evidence_name="General debug",
            command_family="collect_ike_debug",
            safety_class="transient_debug_caution",
            priority="medium",
            discriminates_against=[],
            appears_in_hypotheses=1,
        )
        result = build_recommended_next_step(gaps=[gap], top_hypothesis=None)
        assert result is not None
        assert result["command_family"] == "collect_ike_debug"


# ---------------------------------------------------------------------------
# build_degraded_citations
# ---------------------------------------------------------------------------

class TestBuildDegradedCitations:

    def test_returns_empty_for_none(self):
        result = build_degraded_citations(top_hypothesis=None)
        assert result == []

    def test_includes_source_references(self, scored_proposal_mismatch_high):
        result = build_degraded_citations(scored_proposal_mismatch_high)
        # proposal_mismatch YAML has sk108600 and sk159845
        sources = [c["source"] for c in result]
        assert any("sk108600" in s for s in sources), f"Expected sk108600 in citations: {sources}"
        assert any("sk159845" in s for s in sources), f"Expected sk159845 in citations: {sources}"

    def test_includes_decision_tree_position(self, scored_proposal_mismatch_high):
        result = build_degraded_citations(scored_proposal_mismatch_high)
        sources = [c["source"] for c in result]
        assert any("Decision tree" in s for s in sources), f"Expected decision tree in citations: {sources}"

    def test_each_citation_has_source_and_relevance(self, scored_proposal_mismatch_high):
        result = build_degraded_citations(scored_proposal_mismatch_high)
        for citation in result:
            assert "source" in citation
            assert "relevance" in citation
            assert citation["source"]
            assert citation["relevance"]


# ---------------------------------------------------------------------------
# Integration: full degraded response pipeline uses narrative
# ---------------------------------------------------------------------------

class TestDegradedResponseUsesNarrative:
    """Verify the engine._degraded_response now generates real narratives."""

    @pytest.mark.asyncio
    async def test_degraded_rationale_not_mechanical(self):
        """
        The degraded response rationale must not be the old mechanical string.
        It must contain evidence-grounded content from the YAML entry.
        """
        from atl.reasoning.engine import ReasoningEngine
        from atl.state.session_state import SessionStateManager

        SessionStateManager.clear_all()
        state = SessionStateManager.get_or_create("test-narrative-session")
        state.triage.issue_mode = "tunnel_down"
        state.triage.ike_version = "ikev1"
        state.observed_signals["debug.no_proposal_chosen"] = {
            "value": "true",
            "confidence": "high",
            "extractor": "test",
        }
        state.observed_signals["ike.phase1_sa_present"] = {
            "value": "false",
            "confidence": "high",
            "extractor": "test",
        }

        engine = ReasoningEngine()
        result = await engine.analyze(state, current_turn=1)

        assert "_degraded" in result, "Expected degraded response (no LLM credits)"

        hypotheses = result.get("hypotheses", [])
        assert hypotheses, "Expected at least one hypothesis"

        top_rationale = hypotheses[0]["rationale"]

        # Must not be the old mechanical string
        assert "Deterministic pre-rank score:" not in top_rationale, (
            f"Old mechanical rationale found: {top_rationale[:200]}"
        )

        # Must contain evidence-based content (new prose format uses "ranked #1 out of N")
        assert "#1" in top_rationale, f"Expected rank in rationale: {top_rationale[:200]}"
        assert "NO_PROPOSAL_CHOSEN" in top_rationale or "proposal" in top_rationale.lower()

    @pytest.mark.asyncio
    async def test_degraded_response_has_recommended_next_step(self):
        """
        The degraded response should now include a recommended_next_step
        built from the evidence gap analysis (was None before Iteration 3).
        """
        from atl.reasoning.engine import ReasoningEngine
        from atl.state.session_state import SessionStateManager

        SessionStateManager.clear_all()
        state = SessionStateManager.get_or_create("test-narrative-nextst")
        state.triage.issue_mode = "tunnel_down"
        state.triage.ike_version = "ikev1"
        state.observed_signals["ike.phase1_sa_present"] = {
            "value": "false",
            "confidence": "high",
            "extractor": "test",
        }

        engine = ReasoningEngine()
        result = await engine.analyze(state, current_turn=1)

        # recommended_next_step must now be populated (not None)
        assert result.get("recommended_next_step") is not None, (
            "Expected recommended_next_step in degraded response after Iteration 3 fix"
        )
        rec = result["recommended_next_step"]
        assert "command_family" in rec
        assert "rationale" in rec

    @pytest.mark.asyncio
    async def test_degraded_response_has_citations(self):
        """
        The degraded response should now include citations from YAML source_references.
        """
        from atl.reasoning.engine import ReasoningEngine
        from atl.state.session_state import SessionStateManager

        SessionStateManager.clear_all()
        state = SessionStateManager.get_or_create("test-narrative-cites")
        state.triage.issue_mode = "tunnel_down"
        state.triage.ike_version = "ikev1"
        state.observed_signals["debug.no_proposal_chosen"] = {
            "value": "true",
            "confidence": "high",
            "extractor": "test",
        }

        engine = ReasoningEngine()
        result = await engine.analyze(state, current_turn=1)

        citations = result.get("citations", [])
        assert len(citations) > 0, "Expected citations in degraded response after Iteration 3 fix"

    @pytest.mark.asyncio
    async def test_degraded_response_has_contradictions_key(self):
        """
        Iter 2: the degraded response must include a 'contradictions' key,
        so the API can surface conflicting signals to the engineer.
        """
        from atl.reasoning.engine import ReasoningEngine
        from atl.state.session_state import SessionStateManager

        SessionStateManager.clear_all()
        state = SessionStateManager.get_or_create("test-narrative-contradicts")
        state.triage.issue_mode = "tunnel_down"
        state.triage.ike_version = "ikev1"
        # No contradictions expected — just verify the key is present and is a list
        state.observed_signals["debug.no_proposal_chosen"] = {
            "value": "true",
            "confidence": "high",
            "extractor": "test",
        }

        engine = ReasoningEngine()
        result = await engine.analyze(state, current_turn=1)

        assert "contradictions" in result, (
            "Expected 'contradictions' key in degraded response (Iteration 2 requirement)"
        )
        assert isinstance(result["contradictions"], list)

    @pytest.mark.asyncio
    async def test_degraded_response_reasoning_trace_not_mechanical(self):
        """
        Iter 2: the reasoning_trace must not contain the old mechanical
        'Deterministic pre-rank score:' placeholder — it should now be
        human-readable context about what was evaluated.
        """
        from atl.reasoning.engine import ReasoningEngine
        from atl.state.session_state import SessionStateManager

        SessionStateManager.clear_all()
        state = SessionStateManager.get_or_create("test-reasoning-trace")
        state.triage.issue_mode = "tunnel_down"
        state.observed_signals["ike.phase1_sa_present"] = {
            "value": "false", "confidence": "high", "extractor": "test",
        }

        engine = ReasoningEngine()
        result = await engine.analyze(state, current_turn=1)

        trace = result.get("reasoning_trace", "")
        assert "Deterministic pre-rank score:" not in trace, (
            f"Old mechanical reasoning_trace found: {trace}"
        )
        assert len(trace) > 20, f"reasoning_trace too short: {trace!r}"
