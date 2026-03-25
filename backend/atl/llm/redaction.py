"""Sensitive data redaction before sending to LLM."""

import re

# Patterns that indicate sensitive data
SENSITIVE_PATTERNS: list[tuple[re.Pattern, str]] = [
    # Passwords in command args
    (re.compile(r"(?i)(password\s*[=:]\s*)\S+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(-p\s+)\S+"), r"\1[REDACTED]"),
    # API keys and tokens
    (re.compile(r"(?i)(api[_-]?key\s*[=:]\s*)\S+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(token\s*[=:]\s*)\S+"), r"\1[REDACTED]"),
    # PSK in IKE config
    (re.compile(r"(?i)(pre.?shared.?key\s*[=:]\s*)\S+"), r"\1[REDACTED]"),
    (re.compile(r"(?i)(psk\s*[=:]\s*)\S+"), r"\1[REDACTED]"),
    # SSH private key content
    (
        re.compile(
            r"-----BEGIN [A-Z]+ PRIVATE KEY-----.*?-----END [A-Z]+ PRIVATE KEY-----",
            re.DOTALL,
        ),
        "[PRIVATE_KEY_REDACTED]",
    ),
]


def redact_sensitive(text: str) -> str:
    """Apply all redaction patterns to text."""
    for pattern, replacement in SENSITIVE_PATTERNS:
        text = pattern.sub(replacement, text)
    return text
