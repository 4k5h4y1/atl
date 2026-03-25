"""Tests for EvidenceGapAnalyzer — missing evidence recommendation logic."""

import pytest

import atl.commands.families  # noqa: F401 — triggers _register_all() on import
from atl.knowledge.structured.loader import KnowledgeLoader, TroubleshootingEntry
from atl.reasoning.evidence_gap import EvidenceGapAnalyzer, EvidenceGapRecommendation
from atl.state.evidence_tracker import EvidenceTracker, HypothesisScore


@pytest.fixture
def analyzer() -> EvidenceGapAnalyzer:
    return EvidenceGapAnalyzer()


@pytest.fixture
def all_entries() -> list[TroubleshootingEntry]:
    return KnowledgeLoader().load_all()


@pytest.fixture
def tracker() -> EvidenceTracker:
    return EvidenceTracker()


def score_entries(
    entries: list[TroubleshootingEntry],
    signals: dict,
    tracker: EvidenceTracker,
) -> list[HypothesisScore]:
    """Helper: score entries and return ordered HypothesisScore list."""
    observed = {
        k: {"value": v, "confidence": "high", "extractor": "test"}
        for k, v in signals.items()
    }
    return tracker.score_hypotheses(entries, observed)


class TestEvidenceGapBasic:
    """Basic behavior of EvidenceGapAnalyzer."""

    def test_returns_list(self, analyzer: EvidenceGapAnalyzer, all_entries, tracker):
        """analyze() must always return a list."""
        scored = score_entries(all_entries, {}, tracker)
        result = analyzer.analyze(
            top_hypotheses=scored[:5],
            commands_already_used=[],
            recently_recommended=[],
        )
        assert isinstance(result, list)

    def test_empty_hypotheses_returns_empty(self, analyzer: EvidenceGapAnalyzer):
        """With no top hypotheses, result must be empty."""
        result = analyzer.analyze(
            top_hypotheses=[],
            commands_already_used=[],
            recently_recommended=[],
        )
        assert result == []

    def test_returns_recommendation_objects(
        self, analyzer: EvidenceGapAnalyzer, all_entries, tracker
    ):
        """Each item must be an EvidenceGapRecommendation."""
        scored = score_entries(all_entries, {}, tracker)[:5]
        result = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[],
        )
        for rec in result:
            assert isinstance(rec, EvidenceGapRecommendation)


class TestEvidenceGapPrioritization:
    """Used commands are deprioritized; priority ordering is respected."""

    def test_used_commands_deprioritized(
        self, analyzer: EvidenceGapAnalyzer, all_entries, tracker
    ):
        """A command family already used should appear after unused families."""
        scored = score_entries(all_entries, {}, tracker)[:5]
        # Collect all families the top entries need
        all_families = {
            target.get("command_family", "")
            for hyp in scored
            for target in hyp.entry.missing_evidence_targets
            if target.get("command_family")
        }

        if len(all_families) < 2:
            pytest.skip("Not enough distinct families in test entries to compare ordering")

        # Pick any one family to mark as already used
        used_family = next(iter(all_families))

        result_unused = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[],
        )
        result_with_used = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[used_family],
            recently_recommended=[],
        )

        # The used family should rank lower (appear later) when marked as used
        families_unused = [r.command_family for r in result_unused]
        families_with_used = [r.command_family for r in result_with_used]

        if used_family in families_unused and used_family in families_with_used:
            rank_before = families_unused.index(used_family)
            rank_after = families_with_used.index(used_family)
            assert rank_after >= rank_before, (
                f"Used family '{used_family}' should rank same or lower after marking used, "
                f"but rank went from {rank_before} to {rank_after}"
            )

    def test_high_priority_before_low_priority(
        self, analyzer: EvidenceGapAnalyzer, all_entries, tracker
    ):
        """High-priority recommendations should appear before low-priority ones."""
        scored = score_entries(all_entries, {}, tracker)[:5]
        result = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[],
        )

        # Find pairs where priority differs
        high_indices = [i for i, r in enumerate(result) if r.priority == "high"]
        low_indices = [i for i, r in enumerate(result) if r.priority == "low"]

        if high_indices and low_indices:
            assert min(high_indices) < max(low_indices), (
                "High-priority recommendation should appear before low-priority ones"
            )

    def test_recently_recommended_deprioritized(
        self, analyzer: EvidenceGapAnalyzer, all_entries, tracker
    ):
        """Recently recommended families should sort after non-recently-recommended ones."""
        scored = score_entries(all_entries, {}, tracker)[:5]
        all_families = {
            target.get("command_family", "")
            for hyp in scored
            for target in hyp.entry.missing_evidence_targets
            if target.get("command_family")
        }

        if not all_families:
            pytest.skip("No command families in test entries")

        recent_family = next(iter(all_families))

        result_normal = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[],
        )
        result_recent = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[recent_family],
        )

        families_normal = [r.command_family for r in result_normal]
        families_recent = [r.command_family for r in result_recent]

        if recent_family in families_normal and recent_family in families_recent:
            rank_before = families_normal.index(recent_family)
            rank_after = families_recent.index(recent_family)
            assert rank_after >= rank_before, (
                f"Recently recommended '{recent_family}' should rank same or lower"
            )


class TestEvidenceGapDiscriminatingPower:
    """Families appearing in more hypotheses are ranked higher."""

    def test_family_appearing_in_more_hypotheses_ranked_higher(
        self, analyzer: EvidenceGapAnalyzer, all_entries, tracker
    ):
        """
        If the same command family is referenced in multiple hypotheses,
        its appears_in_hypotheses count should be > 1 and it should
        score higher than a family appearing in only one hypothesis.
        """
        scored = score_entries(all_entries, {}, tracker)[:5]
        result = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[],
        )

        # Find any family with appears_in_hypotheses > 1
        multi_hyp = [r for r in result if r.appears_in_hypotheses > 1]
        single_hyp = [r for r in result if r.appears_in_hypotheses == 1]

        if multi_hyp and single_hyp:
            # Multi-hypothesis families should appear before single-hypothesis ones
            # when priority and used status are equal
            multi_same_priority = [
                r for r in multi_hyp if r.priority == single_hyp[0].priority
            ]
            if multi_same_priority:
                multi_idx = result.index(multi_same_priority[0])
                single_idx = result.index(single_hyp[0])
                assert multi_idx <= single_idx, (
                    f"Family appearing in {multi_same_priority[0].appears_in_hypotheses} "
                    f"hypotheses (rank {multi_idx}) should appear before family appearing "
                    f"in 1 hypothesis (rank {single_idx})"
                )

    def test_appears_in_hypotheses_aggregates_across_entries(
        self, analyzer: EvidenceGapAnalyzer, all_entries, tracker
    ):
        """appears_in_hypotheses must reflect how many hypotheses reference that family."""
        scored = score_entries(all_entries, {}, tracker)[:5]
        result = analyzer.analyze(
            top_hypotheses=scored,
            commands_already_used=[],
            recently_recommended=[],
        )

        # Manually count appearances
        family_counts: dict[str, int] = {}
        for hyp in scored:
            seen_in_this_hyp: set[str] = set()
            for target in hyp.entry.missing_evidence_targets:
                family = target.get("command_family", "")
                if family and family not in seen_in_this_hyp:
                    family_counts[family] = family_counts.get(family, 0) + 1
                    seen_in_this_hyp.add(family)

        for rec in result:
            expected = family_counts.get(rec.command_family, 0)
            assert rec.appears_in_hypotheses == expected, (
                f"Family '{rec.command_family}': expected appears_in_hypotheses={expected}, "
                f"got {rec.appears_in_hypotheses}"
            )
