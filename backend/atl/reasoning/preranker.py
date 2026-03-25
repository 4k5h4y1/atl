"""Deterministic hypothesis pre-ranker (no LLM)."""

from dataclasses import dataclass

from atl.knowledge.structured.loader import TroubleshootingEntry
from atl.knowledge.structured.matcher import EntryMatcher
from atl.state.evidence_tracker import EvidenceTracker, HypothesisScore
from atl.state.session_state import SessionState


@dataclass
class PreRankResult:
    scored_hypotheses: list[HypothesisScore]  # ordered by score desc
    context_dict: dict                         # what context was used
    signal_values: dict[str, str]             # what signals were used
    top_n: list[HypothesisScore]              # top 5 max


class Preranker:
    """
    Step 1 of reasoning: deterministic hypothesis scoring.

    Pipeline:
    1. EntryMatcher.match() → candidate entries
    2. EvidenceTracker.score_hypotheses() → scored + ranked entries
    3. Return top N (default 5)
    """

    MAX_CANDIDATES = 5

    def __init__(self) -> None:
        self.matcher = EntryMatcher()
        self.tracker = EvidenceTracker()

    def rank(self, state: SessionState) -> PreRankResult:
        context = state.to_context_dict()
        signals = state.signals_as_values()

        # Get matching entries
        matched = self.matcher.match(context, signals)

        # Score them
        scored = self.tracker.score_hypotheses(matched, state.observed_signals)

        # Top N only
        top_n = scored[: self.MAX_CANDIDATES]

        return PreRankResult(
            scored_hypotheses=scored,
            context_dict=context,
            signal_values=signals,
            top_n=top_n,
        )
