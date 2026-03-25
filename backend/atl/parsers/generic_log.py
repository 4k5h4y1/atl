"""Fallback parser for unrecognized command output."""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult

_IP_PATTERN = re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")
_VERSION_PATTERN = re.compile(
    r"\bR?\d{2,3}(?:\.\d{1,2}){0,3}\b|\bv\d+\.\d+(?:\.\d+)?\b", re.IGNORECASE
)


class GenericLogParser(BaseParser):
    """Fallback parser that preserves output without extracting structured signals."""

    name = "generic_log"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        return True  # always accepts as fallback

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = ["Processed by generic fallback parser"]

        # Extract any peer IPs visible in the output
        ip_matches = list(dict.fromkeys(_IP_PATTERN.findall(output)))  # deduplicate, preserve order
        if ip_matches:
            signals.append(
                ExtractedSignal(
                    signal_name="conn.peer_ip",
                    signal_value=ip_matches[0],
                    value_type="string",
                    confidence="low",
                    extractor=self.name,
                )
            )
            notes.append(f"IPs found in output: {ip_matches[:5]}")  # log first 5

        # Extract any version strings visible
        version_matches = list(dict.fromkeys(_VERSION_PATTERN.findall(output)))
        if version_matches:
            signals.append(
                ExtractedSignal(
                    signal_name="system.detected_version",
                    signal_value=version_matches[0],
                    value_type="string",
                    confidence="low",
                    extractor=self.name,
                )
            )
            notes.append(f"Version strings found in output: {version_matches[:3]}")

        return ParseResult(
            signals=signals,
            status="unparsed",
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
