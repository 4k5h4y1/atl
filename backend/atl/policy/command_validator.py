"""Command-level validation: checks rendered command strings against policy."""

import structlog

from atl.commands.registry import CommandFamilyRegistry
from atl.policy.blocked_patterns import is_blocked_command

logger = structlog.get_logger()


class CommandValidationResult:
    """Result of command validation."""

    def __init__(self, allowed: bool, reason: str = "") -> None:
        self.allowed = allowed
        self.reason = reason

    def __bool__(self) -> bool:
        return self.allowed

    def __repr__(self) -> str:
        return f"CommandValidationResult(allowed={self.allowed}, reason={self.reason!r})"


class CommandValidator:
    """
    Validates rendered command strings before they are presented to the engineer.

    Checks:
    1. The rendered command string does not match blocked patterns
    2. The command family is in the registry
    3. The safety class is not blocked_config_change
    """

    def validate_command(
        self,
        command: str,
        command_family: str,
    ) -> CommandValidationResult:
        """
        Validate a rendered command string.

        Args:
            command: The rendered command string.
            command_family: The family identifier for registry lookup.

        Returns:
            CommandValidationResult indicating allowed or blocked.
        """
        # Check blocked pattern match on the raw command string
        if is_blocked_command(command):
            logger.error(
                "policy.command_blocked_by_pattern",
                family=command_family,
                command=command[:100],
            )
            return CommandValidationResult(
                allowed=False,
                reason=f"Command matches a blocked pattern: {command[:60]}",
            )

        # Check family registration
        family_info = CommandFamilyRegistry.get(command_family)
        if not family_info:
            logger.warning(
                "policy.unknown_family",
                family=command_family,
            )
            return CommandValidationResult(
                allowed=False,
                reason=f"Unknown command family: '{command_family}'",
            )

        # Check safety class
        if family_info.safety_class == "blocked_config_change":
            logger.error(
                "policy.blocked_safety_class",
                family=command_family,
            )
            return CommandValidationResult(
                allowed=False,
                reason=(
                    f"Command family '{command_family}' is classified as "
                    "blocked_config_change and cannot be recommended."
                ),
            )

        return CommandValidationResult(allowed=True)
