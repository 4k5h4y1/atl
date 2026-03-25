"""Parser registry with decorator pattern for ATL command family parsers."""

import re
from typing import Optional

import structlog

from atl.parsers.base import BaseParser

logger = structlog.get_logger()


class CommandFamilyInfo:
    """Metadata about a registered command family and its parser."""

    family: str
    patterns: list[str]  # regex patterns to match commands
    version_range: tuple[str, str]  # ("R80.10", "R82.10")
    device_roles: list[str]
    safety_class: str  # "safe_read_only", "transient_debug_caution", "blocked_config_change"
    parser_class: type  # the parser class
    description: str


class ParserRegistry:
    """Registry of all command families and their parsers."""

    _families: dict[str, CommandFamilyInfo] = {}

    @classmethod
    def register(
        cls,
        family: str,
        patterns: list[str],
        version_range: tuple[str, str],
        device_roles: list[str],
        safety_class: str,
        description: str = "",
    ):
        """Decorator to register a parser class for a command family."""

        def decorator(parser_class: type) -> type:
            info = CommandFamilyInfo()
            info.family = family
            info.patterns = patterns
            info.version_range = version_range
            info.device_roles = device_roles
            info.safety_class = safety_class
            info.parser_class = parser_class
            info.description = description
            cls._families[family] = info
            logger.debug(
                "parser_registered",
                family=family,
                parser=parser_class.__name__,
                patterns=len(patterns),
            )
            return parser_class

        return decorator

    @classmethod
    def identify_family(cls, command: str) -> Optional[str]:
        """Find which command family a raw command belongs to."""
        command_stripped = command.strip()
        for family, info in cls._families.items():
            for pattern in info.patterns:
                if re.search(pattern, command_stripped, re.IGNORECASE):
                    return family
        return None

    @classmethod
    def get_parser(cls, family: str) -> Optional[BaseParser]:
        """Get instantiated parser for a family."""
        if family not in cls._families:
            return None
        return cls._families[family].parser_class()

    @classmethod
    def get_family_info(cls, family: str) -> Optional[CommandFamilyInfo]:
        return cls._families.get(family)

    @classmethod
    def all_families(cls) -> list[CommandFamilyInfo]:
        return list(cls._families.values())


def register_command_family(
    family: str,
    patterns: list[str],
    version_range: tuple[str, str],
    device_roles: list[str],
    safety_class: str,
    description: str = "",
):
    """Convenience alias for ParserRegistry.register decorator."""
    return ParserRegistry.register(
        family=family,
        patterns=patterns,
        version_range=version_range,
        device_roles=device_roles,
        safety_class=safety_class,
        description=description,
    )
