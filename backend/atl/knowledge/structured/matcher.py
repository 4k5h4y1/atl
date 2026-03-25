"""Match structured troubleshooting entries to a session's current state."""

from typing import Optional
from atl.knowledge.structured.loader import TroubleshootingEntry, KnowledgeLoader


class EntryMatcher:
    """Matches structured troubleshooting entries to session state."""

    def __init__(self):
        loader = KnowledgeLoader()
        self._entries = loader.load_all()

    def match(
        self,
        session_context: dict,
        observed_signals: dict[str, str],
    ) -> list[TroubleshootingEntry]:
        """
        Return entries that match the current session context.

        session_context contains:
          - issue_mode: str or None
          - ike_version: str or None
          - product_version: str or None
          - deployment_mode: str or None
          - was_working_before: bool or None

        observed_signals: dict of signal_name → signal_value (all strings)
        """
        matched = []
        for entry in self._entries:
            if self._entry_matches(entry, session_context, observed_signals):
                matched.append(entry)
        return matched

    def _entry_matches(
        self,
        entry: TroubleshootingEntry,
        ctx: dict,
        signals: dict[str, str],
    ) -> bool:
        """Check if an entry applies given current context and signals."""
        # 1. Check issue_mode match
        if ctx.get("issue_mode") and entry.issue_mode != ctx["issue_mode"]:
            return False

        # 2. Check ike_version match
        ike_version = ctx.get("ike_version")
        if entry.applies_to_ike_version and ike_version:
            if entry.applies_to_ike_version != "both":
                if ike_version != "unknown" and entry.applies_to_ike_version != ike_version:
                    return False

        # 3. Check version applicability
        product_version = ctx.get("product_version")
        if product_version and product_version != "unknown" and entry.applies_to_versions:
            if product_version not in entry.applies_to_versions:
                return False

        # 4. Check preconditions
        for precondition in entry.preconditions:
            if not self._evaluate_precondition(precondition, ctx, signals):
                return False

        return True

    def _evaluate_precondition(
        self,
        precondition: str,
        ctx: dict,
        signals: dict[str, str],
    ) -> bool:
        """
        Evaluate a precondition string.

        Supports these patterns:
        - "issue_mode == tunnel_down"
        - "ike_version == ikev1 OR ike_version == unknown"
        - "ike.phase1_sa_present == true"
        """
        # Handle OR conditions
        if " OR " in precondition:
            parts = precondition.split(" OR ")
            return any(
                self._evaluate_precondition(p.strip(), ctx, signals) for p in parts
            )

        # Parse "field == value" or "signal == value"
        if " == " in precondition:
            lhs, rhs = precondition.split(" == ", 1)
            lhs = lhs.strip()
            rhs = rhs.strip()

            # Check context fields first
            if lhs in ("issue_mode", "ike_version", "deployment_mode", "was_working_before"):
                val = ctx.get(lhs)
                if val is None:
                    return True  # unknown context → don't filter out
                return str(val).lower() == rhs.lower()

            # Check signals
            signal_val = signals.get(lhs)
            if signal_val is None:
                return True  # missing signal → don't filter out (missing_evidence situation)
            return signal_val.lower() == rhs.lower()

        return True  # unknown precondition format → pass
