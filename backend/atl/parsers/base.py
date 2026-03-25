"""Base parser interface and core data classes for ATL signal extraction."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ExtractedSignal:
    """A signal extracted from command output by a parser."""

    signal_name: str  # e.g. "ike.phase1_sa_present"
    signal_value: str  # always string representation
    value_type: str  # "boolean", "string", "numeric", "enum"
    confidence: str  # "high", "medium", "low"
    extractor: str  # module/class name that produced this
    version_applicability: Optional[str] = None
    supersedes_signal_name: Optional[str] = None  # for signal evolution


@dataclass
class ParseResult:
    """Result from a parser attempting to parse command output."""

    signals: list[ExtractedSignal] = field(default_factory=list)
    status: str = "unparsed"  # "parsed", "partial", "unparsed", "unsupported"
    parser_name: str = ""
    parser_version: str = "1.0"
    notes: list[str] = field(default_factory=list)  # parser debug notes


class BaseParser:
    """Abstract base class for all command output parsers."""

    name: str = "base"
    version: str = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        """Return True if this parser can handle the given command."""
        raise NotImplementedError

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        """Parse command output and return extracted signals."""
        raise NotImplementedError
