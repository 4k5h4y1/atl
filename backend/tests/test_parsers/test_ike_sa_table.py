"""Tests for the IkeSaTableParser."""

import pytest

from atl.parsers.ike_sa_table import IkeSaTableParser

COMMAND = "fw tab -t IKE_SA_table -s"


# ---------------------------------------------------------------------------
# Sample output fixtures
# ---------------------------------------------------------------------------

EMPTY_TABLE_OUTPUT = """\
HOST          NAME                  ID    #VALS  #PEAK  #SLINKS
localhost     IKE_SA_table          8171  0      2      0
"""

POPULATED_TABLE_OUTPUT = """\
HOST          NAME                  ID    #VALS  #PEAK  #SLINKS
localhost     IKE_SA_table          8171  3      5      0
"""

MULTI_SLOT_OUTPUT = """\
HOST          NAME                  ID    #VALS  #PEAK  #SLINKS
localhost     IKE_SA_table          8171  2      4      0
localhost     IKE_SA_table          8172  1      3      0
"""

NO_TABLE_OUTPUT = """\
Some unrelated command output
without any IKE table data.
"""

TABLE_HEADER_ONLY = """\
HOST          NAME                  ID    #VALS  #PEAK  #SLINKS
(no rows matched)
IKE_SA_table header mentioned but no data lines
"""


# ---------------------------------------------------------------------------
# can_parse tests
# ---------------------------------------------------------------------------

class TestCanParse:
    def setup_method(self):
        self.parser = IkeSaTableParser()

    def test_can_parse_with_ike_sa_table_in_command(self):
        assert self.parser.can_parse("fw tab -t IKE_SA_table -s", "") is True

    def test_can_parse_with_alternate_form(self):
        assert self.parser.can_parse("fw tab -t IKE_SA_table", "") is True

    def test_cannot_parse_unrelated_command(self):
        assert self.parser.can_parse("vpn tu tlist", "") is False

    def test_cannot_parse_different_table(self):
        assert self.parser.can_parse("fw tab -t SADB -s", "") is False


# ---------------------------------------------------------------------------
# parse() — empty table (0 vals) → ike.phase1_sa_present=false
# ---------------------------------------------------------------------------

class TestParseEmptyTable:
    def setup_method(self):
        self.parser = IkeSaTableParser()
        self.result = self.parser.parse(COMMAND, EMPTY_TABLE_OUTPUT)

    def test_status_is_parsed(self):
        assert self.result.status == "parsed"

    def test_parser_name(self):
        assert self.result.parser_name == "ike_sa_table"

    def test_phase1_sa_present_is_false(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_sa_present"
        )
        assert signal.signal_value == "false"
        assert signal.value_type == "boolean"
        assert signal.confidence == "high"

    def test_phase1_sa_count_is_zero(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_sa_count"
        )
        assert signal.signal_value == "0"
        assert signal.value_type == "numeric"

    def test_extractor_name(self):
        for s in self.result.signals:
            assert s.extractor == "ike_sa_table"


# ---------------------------------------------------------------------------
# parse() — populated table → ike.phase1_sa_present=true
# ---------------------------------------------------------------------------

class TestParsePopulatedTable:
    def setup_method(self):
        self.parser = IkeSaTableParser()
        self.result = self.parser.parse(COMMAND, POPULATED_TABLE_OUTPUT)

    def test_status_is_parsed(self):
        assert self.result.status == "parsed"

    def test_phase1_sa_present_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_sa_present"
        )
        assert signal.signal_value == "true"

    def test_phase1_sa_count_is_correct(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_sa_count"
        )
        assert signal.signal_value == "3"


# ---------------------------------------------------------------------------
# parse() — multiple slots summed correctly
# ---------------------------------------------------------------------------

class TestParseMultiSlot:
    def setup_method(self):
        self.parser = IkeSaTableParser()
        self.result = self.parser.parse(COMMAND, MULTI_SLOT_OUTPUT)

    def test_sa_count_is_summed(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_sa_count"
        )
        assert signal.signal_value == "3"  # 2 + 1

    def test_sa_present_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_sa_present"
        )
        assert signal.signal_value == "true"


# ---------------------------------------------------------------------------
# parse() — unrelated output → unparsed
# ---------------------------------------------------------------------------

class TestParseNoTableOutput:
    def setup_method(self):
        self.parser = IkeSaTableParser()
        self.result = self.parser.parse(COMMAND, NO_TABLE_OUTPUT)

    def test_status_is_unparsed(self):
        assert self.result.status == "unparsed"

    def test_no_signals_extracted(self):
        assert self.result.signals == []

    def test_has_notes(self):
        assert len(self.result.notes) > 0


# ---------------------------------------------------------------------------
# parse() — header found but no data rows → partial
# ---------------------------------------------------------------------------

class TestParseHeaderOnly:
    def setup_method(self):
        self.parser = IkeSaTableParser()
        self.result = self.parser.parse(COMMAND, TABLE_HEADER_ONLY)

    def test_status_is_partial(self):
        assert self.result.status == "partial"

    def test_no_signals(self):
        assert self.result.signals == []


# ---------------------------------------------------------------------------
# Registry integration
# ---------------------------------------------------------------------------

class TestRegistryIntegration:
    def test_parser_registered_under_correct_family(self):
        # Importing atl.parsers ensures decorators run
        import atl.parsers  # noqa: F401
        from atl.parsers.registry import ParserRegistry

        family = ParserRegistry.identify_family("fw tab -t IKE_SA_table -s")
        assert family == "inspect_phase1_state"

    def test_get_parser_returns_ike_sa_table_parser(self):
        import atl.parsers  # noqa: F401
        from atl.parsers.registry import ParserRegistry

        parser = ParserRegistry.get_parser("inspect_phase1_state")
        assert parser is not None
        assert parser.name == "ike_sa_table"
