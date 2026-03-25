"""Transcript cleaning pipeline for ATL ingestion."""

import re
from dataclasses import dataclass, field


@dataclass
class CleaningAction:
    action: str       # e.g., "strip_ansi", "remove_pagination"
    count: int = 0    # how many substitutions made


@dataclass
class CleaningResult:
    cleaned_text: str
    actions: list[CleaningAction]
    original_length: int
    cleaned_length: int


class TranscriptCleaner:
    """Cleans raw terminal transcripts for ATL ingestion."""

    # ANSI CSI escape sequences: ESC [ ... letter
    _ANSI_CSI_RE = re.compile(r'\x1b\[[0-9;]*[a-zA-Z]')
    # ANSI OSC title sequences: ESC ] ... BEL
    _ANSI_OSC_RE = re.compile(r'\x1b\][^\x07]*\x07')
    # Terminal title sequences (belt-and-suspenders catch for OSC 0 and OSC 2)
    _TERMINAL_TITLE_RE = re.compile(r'\x1b\][02];[^\x07]*\x07')
    # Pagination prompts on their own line (case-insensitive)
    _PAGINATION_RE = re.compile(
        r'^\s*(?:--More--|Press any key to continue|<space>|\(END\))\s*$',
        re.IGNORECASE | re.MULTILINE,
    )
    # More than 2 consecutive blank lines
    _MULTI_BLANK_RE = re.compile(r'\n{4,}')  # 4+ newlines = 3+ blank lines

    def clean(self, raw_text: str) -> CleaningResult:
        """Run full cleaning pipeline in order."""
        original_length = len(raw_text)
        actions: list[CleaningAction] = []
        text = raw_text

        # 1. strip_ansi
        text, count = self._apply_re(text, self._ANSI_CSI_RE, '')
        actions.append(CleaningAction(action='strip_ansi', count=count))

        # strip OSC sequences as part of ANSI step (lumped into strip_ansi total)
        text, osc_count = self._apply_re(text, self._ANSI_OSC_RE, '')
        actions[-1].count += osc_count

        # 2. normalize_line_endings
        before = text
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        norm_count = before.count('\r\n') + before.replace('\r\n', '').count('\r')
        actions.append(CleaningAction(action='normalize_line_endings', count=norm_count))

        # 3. remove_pagination
        text, count = self._apply_re(text, self._PAGINATION_RE, '')
        actions.append(CleaningAction(action='remove_pagination', count=count))

        # 4. collapse_blank_lines — more than 2 consecutive blank lines → 2 blank lines
        # 2 blank lines = 3 newlines in a row (\n\n\n)
        # We replace runs of 4+ newlines with exactly 3
        text, count = self._apply_re(text, self._MULTI_BLANK_RE, '\n\n\n')
        actions.append(CleaningAction(action='collapse_blank_lines', count=count))

        # 5. strip_terminal_titles
        text, count = self._apply_re(text, self._TERMINAL_TITLE_RE, '')
        actions.append(CleaningAction(action='strip_terminal_titles', count=count))

        # 6. strip_carriage_returns — any remaining \r
        before = text
        text = text.replace('\r', '')
        cr_count = before.count('\r')
        actions.append(CleaningAction(action='strip_carriage_returns', count=cr_count))

        return CleaningResult(
            cleaned_text=text,
            actions=actions,
            original_length=original_length,
            cleaned_length=len(text),
        )

    @staticmethod
    def _apply_re(text: str, pattern: re.Pattern[str], replacement: str) -> tuple[str, int]:
        """Apply a regex substitution and return (new_text, match_count)."""
        count = len(pattern.findall(text))
        new_text = pattern.sub(replacement, text)
        return new_text, count
