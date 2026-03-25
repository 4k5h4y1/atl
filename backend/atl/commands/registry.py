"""Command family registry for the renderer side."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class CommandFamily:
    """Metadata for a command family used in ATL command rendering."""

    family: str
    description: str
    example_commands: list[str]
    safety_class: str  # "safe_read_only", "transient_debug_caution", "blocked_config_change"
    device_roles: list[str]
    version_range: tuple[str, str]
    caution_notes: list[str] = field(default_factory=list)


class CommandFamilyRegistry:
    """Registry of all known command families with metadata."""

    _registry: dict[str, CommandFamily] = {}

    @classmethod
    def register(cls, family: CommandFamily) -> None:
        cls._registry[family.family] = family

    @classmethod
    def get(cls, family_name: str) -> Optional[CommandFamily]:
        return cls._registry.get(family_name)

    @classmethod
    def all(cls) -> list[CommandFamily]:
        return list(cls._registry.values())
