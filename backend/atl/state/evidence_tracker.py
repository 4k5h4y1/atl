"""Maps observed signals to hypotheses and computes confidence scores."""

from dataclasses import dataclass, field
from atl.knowledge.structured.loader import TroubleshootingEntry


@dataclass
class HypothesisScore:
    entry: TroubleshootingEntry
    supporting_signals: list[dict] = field(default_factory=list)
    contradicting_signals: list[dict] = field(default_factory=list)
    score: float = 0.0
    confidence_band: str = "low"


class EvidenceTracker:
    """Maps observed signals to hypothesis entries and computes scores."""

    STRENGTH_SCORES: dict[str, float] = {"strong": 3.0, "moderate": 1.5, "weak": 0.5}

    def score_hypotheses(
        self,
        entries: list[TroubleshootingEntry],
        observed_signals: dict[str, dict],
    ) -> list[HypothesisScore]:
        """
        For each entry, compute a score based on:
        - Supporting signals present: +STRENGTH_SCORES[strength]
        - Contradicting signals present: -STRENGTH_SCORES[strength] * 2

        Sort by score descending.
        """
        scored = []
        signal_values = {k: v["value"] for k, v in observed_signals.items()}

        for entry in entries:
            supporting = []
            contradicting = []
            score = 0.0

            for sig_spec in entry.supporting_signals:
                name = sig_spec["signal_name"]
                if name in signal_values:
                    val = signal_values[name]
                    expected = sig_spec.get("expected_value")
                    # If expected_value is specified, only count as supporting
                    # when the actual value matches the expected value.
                    # A signal that says "mismatch=false" does NOT support a
                    # hypothesis that requires mismatch to be detected.
                    if expected is not None and val.lower() != expected.lower():
                        continue
                    strength = sig_spec.get("strength", "weak")
                    points = self.STRENGTH_SCORES.get(strength, 0.5)
                    score += points
                    supporting.append({
                        "signal_name": name,
                        "value": val,
                        "strength": strength,
                        "description": sig_spec.get("description", ""),
                    })

            for sig_spec in entry.contradicting_signals:
                name = sig_spec["signal_name"]
                if name in signal_values:
                    val = signal_values[name]
                    expected = sig_spec.get("expected_value")
                    # If expected_value is specified, only penalise when the
                    # actual value matches the contradicting expected value.
                    # A signal that says "phase1_sa=false" should not penalise
                    # a hypothesis that only contradicts when SA is present.
                    if expected is not None and val.lower() != expected.lower():
                        continue
                    strength = sig_spec.get("strength", "weak")
                    points = self.STRENGTH_SCORES.get(strength, 0.5) * 2
                    score -= points
                    contradicting.append({
                        "signal_name": name,
                        "value": val,
                        "strength": strength,
                        "description": sig_spec.get("description", ""),
                    })

            # Determine confidence band
            if score >= 5.0 and len(contradicting) == 0:
                confidence = "high"
            elif score >= 2.0:
                confidence = "medium"
            else:
                confidence = "low"

            scored.append(HypothesisScore(
                entry=entry,
                supporting_signals=supporting,
                contradicting_signals=contradicting,
                score=score,
                confidence_band=confidence,
            ))

        scored.sort(key=lambda h: h.score, reverse=True)
        return scored
