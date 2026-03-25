"""Tests for atl.ingestion.cleaner.TranscriptCleaner."""

import pytest

from atl.ingestion.cleaner import CleaningResult, TranscriptCleaner


@pytest.fixture()
def cleaner() -> TranscriptCleaner:
    return TranscriptCleaner()


# ---------------------------------------------------------------------------
# ANSI escape stripping
# ---------------------------------------------------------------------------

class TestStripAnsi:
    def test_removes_csi_colour_codes(self, cleaner: TranscriptCleaner) -> None:
        raw = "\x1b[31mHello\x1b[0m World"
        result = cleaner.clean(raw)
        assert result.cleaned_text == "Hello World"

    def test_removes_csi_cursor_movement(self, cleaner: TranscriptCleaner) -> None:
        raw = "\x1b[2J\x1b[H[Expert@GW01:0]# "
        result = cleaner.clean(raw)
        assert "\x1b[" not in result.cleaned_text

    def test_removes_osc_title_sequence(self, cleaner: TranscriptCleaner) -> None:
        raw = "\x1b]0;GW01 - terminal\x07[Expert@GW01:0]# fw ver"
        result = cleaner.clean(raw)
        assert "\x1b]" not in result.cleaned_text
        assert "fw ver" in result.cleaned_text

    def test_strip_ansi_action_recorded(self, cleaner: TranscriptCleaner) -> None:
        raw = "\x1b[32mgreen\x1b[0m"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "strip_ansi")
        assert action.count >= 2  # two CSI sequences

    def test_no_ansi_no_change(self, cleaner: TranscriptCleaner) -> None:
        raw = "[Expert@GW01:0]# fw ver\nR81.10"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "strip_ansi")
        assert action.count == 0

    def test_text_without_ansi_unchanged(self, cleaner: TranscriptCleaner) -> None:
        raw = "plain text output"
        result = cleaner.clean(raw)
        assert result.cleaned_text == "plain text output"


# ---------------------------------------------------------------------------
# Pagination removal
# ---------------------------------------------------------------------------

class TestRemovePagination:
    def test_removes_more_prompt(self, cleaner: TranscriptCleaner) -> None:
        raw = "line one\n--More--\nline two"
        result = cleaner.clean(raw)
        assert "--More--" not in result.cleaned_text
        assert "line one" in result.cleaned_text
        assert "line two" in result.cleaned_text

    def test_removes_press_any_key(self, cleaner: TranscriptCleaner) -> None:
        raw = "output\nPress any key to continue\nnext line"
        result = cleaner.clean(raw)
        assert "Press any key to continue" not in result.cleaned_text

    def test_removes_space_prompt(self, cleaner: TranscriptCleaner) -> None:
        raw = "data\n<space>\nmore data"
        result = cleaner.clean(raw)
        assert "<space>" not in result.cleaned_text

    def test_removes_end_prompt(self, cleaner: TranscriptCleaner) -> None:
        raw = "data\n(END)\nnext"
        result = cleaner.clean(raw)
        assert "(END)" not in result.cleaned_text

    def test_case_insensitive_more(self, cleaner: TranscriptCleaner) -> None:
        raw = "data\n--more--\nother"
        result = cleaner.clean(raw)
        assert "--more--" not in result.cleaned_text

    def test_pagination_action_recorded(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\n--More--\nb\n--More--\nc"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "remove_pagination")
        assert action.count == 2

    def test_no_pagination_count_zero(self, cleaner: TranscriptCleaner) -> None:
        raw = "clean output with no pagination"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "remove_pagination")
        assert action.count == 0


# ---------------------------------------------------------------------------
# Blank line collapse
# ---------------------------------------------------------------------------

class TestCollapseBlankLines:
    def test_three_blank_lines_collapsed(self, cleaner: TranscriptCleaner) -> None:
        # 3 blank lines = 4 \n in a row
        raw = "a\n\n\n\nb"
        result = cleaner.clean(raw)
        # Should be at most 2 blank lines (3 \n) between a and b
        assert "\n\n\n\n" not in result.cleaned_text

    def test_two_blank_lines_preserved(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\n\n\nb"
        result = cleaner.clean(raw)
        # Exactly 2 blank lines (3 \n) should be preserved
        assert "a\n\n\nb" in result.cleaned_text

    def test_one_blank_line_preserved(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\n\nb"
        result = cleaner.clean(raw)
        assert "a\n\nb" in result.cleaned_text

    def test_collapse_action_recorded_when_triggered(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\n\n\n\n\nb"  # 4 blank lines
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "collapse_blank_lines")
        assert action.count >= 1

    def test_no_collapse_when_not_needed(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\nb\nc"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "collapse_blank_lines")
        assert action.count == 0


# ---------------------------------------------------------------------------
# Line ending normalisation
# ---------------------------------------------------------------------------

class TestNormalizeLineEndings:
    def test_crlf_converted_to_lf(self, cleaner: TranscriptCleaner) -> None:
        raw = "line one\r\nline two\r\nline three"
        result = cleaner.clean(raw)
        assert "\r\n" not in result.cleaned_text
        assert "line one\nline two\nline three" in result.cleaned_text

    def test_bare_cr_converted_to_lf(self, cleaner: TranscriptCleaner) -> None:
        raw = "line one\rline two"
        result = cleaner.clean(raw)
        assert "\r" not in result.cleaned_text

    def test_mixed_endings_all_converted(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\r\nb\rc\nd"
        result = cleaner.clean(raw)
        assert "\r" not in result.cleaned_text

    def test_action_count_includes_crlf(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\r\nb\r\nc"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "normalize_line_endings")
        assert action.count >= 2

    def test_lf_only_unchanged(self, cleaner: TranscriptCleaner) -> None:
        raw = "a\nb\nc"
        result = cleaner.clean(raw)
        action = next(a for a in result.actions if a.action == "normalize_line_endings")
        assert action.count == 0


# ---------------------------------------------------------------------------
# CleaningResult metadata
# ---------------------------------------------------------------------------

class TestCleaningResult:
    def test_original_length_tracked(self, cleaner: TranscriptCleaner) -> None:
        raw = "hello"
        result = cleaner.clean(raw)
        assert result.original_length == len(raw)

    def test_cleaned_length_matches_output(self, cleaner: TranscriptCleaner) -> None:
        raw = "\x1b[31mhi\x1b[0m"
        result = cleaner.clean(raw)
        assert result.cleaned_length == len(result.cleaned_text)

    def test_all_action_names_present(self, cleaner: TranscriptCleaner) -> None:
        result = cleaner.clean("text")
        action_names = {a.action for a in result.actions}
        expected = {
            "strip_ansi",
            "normalize_line_endings",
            "remove_pagination",
            "collapse_blank_lines",
            "strip_terminal_titles",
            "strip_carriage_returns",
        }
        assert expected == action_names
