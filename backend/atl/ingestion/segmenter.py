"""Turn-boundary detection for ATL ingestion."""

import re
from dataclasses import dataclass
from typing import Optional


@dataclass
class RawTurn:
    sequence_number: int
    device_role: Optional[str]       # "gateway", "management", "unknown"
    host_identifier: Optional[str]   # hostname from prompt
    raw_command: str
    raw_output: str
    prompt_matched: str              # which prompt pattern matched


class TranscriptSegmenter:
    """Segments cleaned transcripts into command-output turns."""

    # Prompt patterns for Check Point environments.
    # Must be tried in order — more specific first.
    # Each tuple: (pattern, device_role, description)
    PROMPT_PATTERNS: list[tuple[str, str, str]] = [
        (r'^\[Expert@([^\]:]+)(?::\d+)?\]#\s*', 'gateway', 'Expert shell on gateway'),
        (r'^\[admin@([^\]:]+)(?::\d+)?\]#\s*', 'gateway', 'Admin shell on gateway'),
        (r'^([A-Za-z0-9_-]+)#\s*', 'unknown', 'Hostname shell prompt'),
        (r'^FW>\s*', 'gateway', 'FW expert prompt'),
        (r'^SmartConsole>\s*', 'management', 'SmartConsole prompt'),
        (r'^MDS>\s*', 'management', 'MDS prompt'),
        (r'^([A-Za-z0-9_-]+)>\s*', 'unknown', 'Generic router/device prompt'),
    ]

    def __init__(self) -> None:
        # Pre-compile patterns for efficiency
        self._compiled: list[tuple[re.Pattern[str], str, str]] = [
            (re.compile(pat), role, desc)
            for pat, role, desc in self.PROMPT_PATTERNS
        ]

    def segment(self, cleaned_text: str) -> list[RawTurn]:
        """Split cleaned text into turns at prompt boundaries."""
        lines = cleaned_text.splitlines()
        turns: list[RawTurn] = []

        # Each pending_* accumulates state for the turn being assembled
        pending_prompt_text: Optional[str] = None
        pending_role: Optional[str] = None
        pending_host: Optional[str] = None
        pending_desc: Optional[str] = None
        pending_command_parts: list[str] = []
        pending_output_lines: list[str] = []
        in_command_continuation = False  # True while reading \ continuation lines

        def flush_turn(sequence: int) -> Optional[RawTurn]:
            """Assemble and return a RawTurn from pending state."""
            if pending_prompt_text is None:
                return None
            raw_command = '\n'.join(pending_command_parts).rstrip()
            raw_output = '\n'.join(pending_output_lines).strip()
            return RawTurn(
                sequence_number=sequence,
                device_role=pending_role,
                host_identifier=pending_host,
                raw_command=raw_command,
                raw_output=raw_output,
                prompt_matched=pending_desc or '',
            )

        sequence_counter = 0

        for line in lines:
            matched_pattern, matched_role, matched_host, matched_desc, remainder = \
                self._match_prompt(line)

            if matched_pattern is not None:
                # We hit a new prompt — flush the previous turn first
                if pending_prompt_text is not None:
                    sequence_counter += 1
                    turn = flush_turn(sequence_counter)
                    if turn is not None:
                        turns.append(turn)

                # Start new turn
                pending_prompt_text = matched_pattern
                pending_role = matched_role
                pending_host = matched_host
                pending_desc = matched_desc
                pending_output_lines = []

                # The remainder after the prompt is the start of the command
                cmd_start = remainder.rstrip()
                pending_command_parts = [cmd_start] if cmd_start else []
                # Check for line continuation
                in_command_continuation = cmd_start.endswith('\\')

            elif pending_prompt_text is not None:
                if in_command_continuation:
                    # Still reading a multi-line command
                    pending_command_parts.append(line)
                    in_command_continuation = line.rstrip().endswith('\\')
                else:
                    pending_output_lines.append(line)
            # else: preamble before first prompt — skip

        # Flush last turn
        if pending_prompt_text is not None:
            sequence_counter += 1
            turn = flush_turn(sequence_counter)
            if turn is not None:
                turns.append(turn)

        return turns

    def _match_prompt(
        self,
        line: str,
    ) -> tuple[Optional[str], Optional[str], Optional[str], Optional[str], str]:
        """Try each prompt pattern against the line.

        Returns (matched_pattern_str, role, host_identifier, description, remainder_after_prompt).
        If no match, all Optional fields are None and remainder is the original line.
        """
        for compiled, role, desc in self._compiled:
            m = compiled.match(line)
            if m is None:
                continue

            matched_full = m.group(0)
            remainder = line[m.end():]

            # Extract hostname from first capture group if present
            host: Optional[str] = None
            if m.lastindex and m.lastindex >= 1:
                host = m.group(1)

            # Refine role/host for patterns without a capture group
            if role == 'gateway' and host is None:
                # FW> prompt — no hostname
                host = None
            if role == 'management' and host is None:
                host = None

            return matched_full, role, host, desc, remainder

        return None, None, None, None, line
