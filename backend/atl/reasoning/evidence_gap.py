"""Evidence gap analyzer — what should be collected next."""

from dataclasses import dataclass

from atl.commands.registry import CommandFamilyRegistry
from atl.state.evidence_tracker import HypothesisScore


@dataclass
class EvidenceGapRecommendation:
    evidence_name: str
    command_family: str
    safety_class: str
    priority: str  # high, medium, low
    discriminates_against: list[str]  # competing hypothesis IDs
    appears_in_hypotheses: int  # how many top candidates need this


class EvidenceGapAnalyzer:
    """
    Step 2 of reasoning: identify most valuable missing evidence.

    Looks at the top N hypotheses and finds missing_evidence_targets
    that would best discriminate between them.
    Weights by:
    - Priority (high > medium > low)
    - Discriminating power (how many hypotheses it separates)
    - Safety class (safe_read_only > transient_debug_caution)
    - Not already in command_families_used
    """

    PRIORITY_SCORE: dict[str, int] = {"high": 3, "medium": 2, "low": 1}
    SAFETY_SCORE: dict[str, int] = {
        "safe_read_only": 2,
        "transient_debug_caution": 1,
        "blocked_config_change": -999,
    }

    def analyze(
        self,
        top_hypotheses: list[HypothesisScore],
        commands_already_used: list[str],
        recently_recommended: list[str],
    ) -> list[EvidenceGapRecommendation]:
        """Return ordered list of evidence collection recommendations."""

        # Aggregate evidence targets across all top hypotheses
        gap_map: dict[str, EvidenceGapRecommendation] = {}

        for hyp in top_hypotheses:
            for target in hyp.entry.missing_evidence_targets:
                family = target.get("command_family", "")
                if not family:
                    continue

                if family in gap_map:
                    # Increment count and merge discriminates_against
                    gap_map[family].appears_in_hypotheses += 1
                    for h in target.get("discriminates_against", []):
                        if h not in gap_map[family].discriminates_against:
                            gap_map[family].discriminates_against.append(h)
                else:
                    family_info = CommandFamilyRegistry.get(family)
                    safety = family_info.safety_class if family_info else "safe_read_only"

                    gap_map[family] = EvidenceGapRecommendation(
                        evidence_name=target.get("evidence_name", family),
                        command_family=family,
                        safety_class=safety,
                        priority=target.get("priority", "medium"),
                        discriminates_against=list(target.get("discriminates_against", [])),
                        appears_in_hypotheses=1,
                    )

        # Sort by: not-already-used, not-recently-recommended, priority, discriminating power, safety
        def sort_key(rec: EvidenceGapRecommendation) -> tuple:
            already_used = rec.command_family in commands_already_used
            recently_rec = rec.command_family in recently_recommended
            priority_score = self.PRIORITY_SCORE.get(rec.priority, 1)
            safety_score = self.SAFETY_SCORE.get(rec.safety_class, 0)
            return (
                already_used,
                recently_rec,
                -priority_score,
                -rec.appears_in_hypotheses,
                -safety_score,
            )

        sorted_recs = sorted(gap_map.values(), key=sort_key)
        return sorted_recs
