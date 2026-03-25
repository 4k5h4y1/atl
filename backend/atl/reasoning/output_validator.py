"""Schema + policy validation of LLM output."""

import structlog

from atl.commands.registry import CommandFamilyRegistry

logger = structlog.get_logger()

REQUIRED_TOP_LEVEL = [
    "after_turn",
    "hypotheses",
    "recommended_next_step",
]


class ValidationError:
    def __init__(self, field: str, message: str) -> None:
        self.field = field
        self.message = message

    def __repr__(self) -> str:
        return f"ValidationError({self.field}: {self.message})"


class OutputValidator:
    """
    Step 5: Validate LLM output against schema and policy.

    Checks:
    1. JSON schema completeness
    2. Command family exists in registry
    3. Safety class is correctly assigned
    4. No blocked_config_change commands
    5. Caution notes present for transient_debug_caution
    6. Command not in recently_recommended (unless justified)
    """

    def validate(
        self,
        output: dict,
        session_state,
        recently_recommended: list[str],
    ) -> tuple[bool, list[ValidationError], dict]:
        """
        Returns (is_valid, errors, cleaned_output).
        If partially valid, cleaned_output has offending fields stripped.
        """
        errors: list[ValidationError] = []

        # 1. Schema check
        for field in REQUIRED_TOP_LEVEL:
            if field not in output:
                errors.append(ValidationError(field, f"Missing required field: {field}"))

        if errors:
            return False, errors, output

        # 2. Validate recommended_next_step
        next_step = output.get("recommended_next_step")
        if next_step is not None:
            family = next_step.get("command_family", "")

            # Check family exists
            family_info = CommandFamilyRegistry.get(family)
            if not family_info:
                errors.append(
                    ValidationError(
                        "recommended_next_step.command_family",
                        f"Unknown command family: '{family}'",
                    )
                )
                output["recommended_next_step"] = None
                logger.warning(
                    "reasoning.policy_violation",
                    violation="unknown_family",
                    family=family,
                )
            else:
                # Check safety class matches registry
                if next_step.get("safety_class") != family_info.safety_class:
                    # Fix it rather than reject
                    output["recommended_next_step"]["safety_class"] = family_info.safety_class
                    logger.warning(
                        "reasoning.policy_violation",
                        violation="wrong_safety_class",
                        family=family,
                    )

                # Check not blocked
                if family_info.safety_class == "blocked_config_change":
                    errors.append(
                        ValidationError(
                            "recommended_next_step.command_family",
                            f"Command family '{family}' is blocked (config change)",
                        )
                    )
                    output["recommended_next_step"] = None
                    logger.error(
                        "reasoning.policy_violation",
                        violation="blocked_config_change",
                        family=family,
                    )

                # Check caution notes for debug commands
                elif family_info.safety_class == "transient_debug_caution":
                    caution_notes = next_step.get("caution_notes", [])
                    if not caution_notes:
                        output["recommended_next_step"]["caution_notes"] = [
                            "This is a transient debug command — run for limited duration and stop when done."
                        ]

                # Check recently recommended — log but don't block
                if family in recently_recommended:
                    logger.info(
                        "reasoning.policy_note",
                        note="recently_recommended",
                        family=family,
                        why_now=next_step.get("why_now", ""),
                    )

        # 3. Validate hypotheses list
        hypotheses = output.get("hypotheses", [])
        if not isinstance(hypotheses, list):
            errors.append(ValidationError("hypotheses", "Must be a list"))

        is_valid = len(errors) == 0
        return is_valid, errors, output
