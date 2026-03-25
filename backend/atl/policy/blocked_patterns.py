"""Regex patterns for detecting blocked configuration-change commands."""

import re

BLOCKED_PATTERNS: list[re.Pattern] = [
    re.compile(r"\bset\s+\w", re.IGNORECASE),
    re.compile(r"\badd\s+\w", re.IGNORECASE),
    re.compile(r"\bdelete\s+\w", re.IGNORECASE),
    re.compile(r"\bcpstop\b", re.IGNORECASE),
    re.compile(r"\bcpstart\b", re.IGNORECASE),
    re.compile(r"\bcprestart\b", re.IGNORECASE),
    re.compile(r"\binstaller\b", re.IGNORECASE),
    re.compile(r"\bclish\s+-c\s+[\"\'](set|add|delete)", re.IGNORECASE),
    re.compile(r"\bfw\s+unloadlocal\b", re.IGNORECASE),
    re.compile(r"\bfw\s+fetch\b", re.IGNORECASE),
]


def is_blocked_command(command: str) -> bool:
    """Return True if command matches any blocked pattern."""
    return any(p.search(command) for p in BLOCKED_PATTERNS)
