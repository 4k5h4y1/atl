"""Schema enforcement for LLM output — delegates detailed checks to OutputValidator."""

from typing import Any

import structlog

from atl.reasoning.output_validator import OutputValidator, ValidationError

logger = structlog.get_logger()

# Required top-level fields in a hypothesis snapshot response
SNAPSHOT_REQUIRED_FIELDS = [
    "after_turn",
    "environment",
    "triage_context",
    "hypotheses",
    "recommended_next_step",
    "citations",
    "decision_tree_position",
]

# Required fields within each hypothesis
HYPOTHESIS_REQUIRED_FIELDS = [
    "id",
    "rank",
    "label",
    "confidence_band",
]


class SchemaEnforcer:
    """
    Enforces the output schema on LLM-produced snapshots.

    Delegates command-family policy to OutputValidator.
    Provides standalone structural checks that can be used
    independently (e.g. for evaluation or replay pipelines).
    """

    def __init__(self) -> None:
        self._validator = OutputValidator()

    def enforce(
        self,
        output: dict[str, Any],
        session_state: Any,
        recently_recommended: list[str],
    ) -> tuple[bool, list[ValidationError], dict[str, Any]]:
        """
        Run full schema + policy enforcement.

        Returns:
            (is_valid, errors, cleaned_output)
        """
        return self._validator.validate(output, session_state, recently_recommended)

    def check_structure(self, output: dict[str, Any]) -> list[str]:
        """
        Lightweight structural check — returns list of missing field descriptions.
        Does NOT check policy (command families, safety classes, etc.).
        """
        issues: list[str] = []

        for field in SNAPSHOT_REQUIRED_FIELDS:
            if field not in output:
                issues.append(f"Missing top-level field: '{field}'")

        hypotheses = output.get("hypotheses")
        if hypotheses is not None:
            if not isinstance(hypotheses, list):
                issues.append("'hypotheses' must be a list")
            else:
                for i, hyp in enumerate(hypotheses):
                    if not isinstance(hyp, dict):
                        issues.append(f"hypotheses[{i}] must be a dict")
                        continue
                    for req in HYPOTHESIS_REQUIRED_FIELDS:
                        if req not in hyp:
                            issues.append(f"hypotheses[{i}] missing field: '{req}'")

        return issues

    def patch_safety_class(
        self, output: dict[str, Any]
    ) -> dict[str, Any]:
        """
        Correct the safety_class on recommended_next_step using the registry.
        Returns the (possibly mutated) output dict in-place.
        """
        from atl.policy.safety_classifier import classify_family

        next_step = output.get("recommended_next_step")
        if next_step and isinstance(next_step, dict):
            family = next_step.get("command_family", "")
            if family:
                correct_class = classify_family(family)
                if next_step.get("safety_class") != correct_class:
                    logger.warning(
                        "schema_enforcer.safety_class_patched",
                        family=family,
                        original=next_step.get("safety_class"),
                        corrected=correct_class,
                    )
                    output["recommended_next_step"]["safety_class"] = correct_class

        return output
