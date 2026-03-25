"""Safety classification helpers for command families and rendered commands."""

from atl.commands.registry import CommandFamilyRegistry
from atl.policy.blocked_patterns import is_blocked_command

# Canonical safety class constants
SAFE_READ_ONLY = "safe_read_only"
TRANSIENT_DEBUG_CAUTION = "transient_debug_caution"
BLOCKED_CONFIG_CHANGE = "blocked_config_change"

SAFETY_CLASSES = {SAFE_READ_ONLY, TRANSIENT_DEBUG_CAUTION, BLOCKED_CONFIG_CHANGE}


def classify_family(command_family: str) -> str:
    """
    Return the safety class of a registered command family.

    Returns BLOCKED_CONFIG_CHANGE if the family is unknown (fail-safe default).
    """
    family_info = CommandFamilyRegistry.get(command_family)
    if family_info is None:
        return BLOCKED_CONFIG_CHANGE
    return family_info.safety_class


def classify_command_string(command: str, command_family: str) -> str:
    """
    Determine the effective safety class for a rendered command string.

    If the command string itself matches a blocked pattern, treat it as
    blocked regardless of the registered family safety class.
    """
    if is_blocked_command(command):
        return BLOCKED_CONFIG_CHANGE
    return classify_family(command_family)


def requires_caution_note(safety_class: str) -> bool:
    """Return True if this safety class requires a caution note."""
    return safety_class == TRANSIENT_DEBUG_CAUTION


def is_runnable(safety_class: str) -> bool:
    """Return True if a command with this safety class may be recommended."""
    return safety_class in {SAFE_READ_ONLY, TRANSIENT_DEBUG_CAUTION}
