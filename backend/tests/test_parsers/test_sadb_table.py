"""Tests for the SadbTableParser (Iteration 4 — Phase 2 parser).

Covers:
  - Empty SADB (Phase 2 negotiation failed)
  - Populated SADB (Phase 2 SAs active)
  - Verbose output with peer IPs
  - Duplicate SPI (encryption domain overlap indicator)
  - No SADB in output (wrong command)
  - Dispatcher registration
"""

import pytest

from atl.parsers.sadb_table import SadbTableParser

COMMAND = "fw tab -t SADB -s"
VERBOSE_COMMAND = "fw tab -t SADB -u"

# ---------------------------------------------------------------------------
# Output fixtures
# ---------------------------------------------------------------------------

EMPTY_SADB_OUTPUT = """\
HOST          NAME    ID    #VALS  #PEAK  #SLINKS
localhost     SADB    4096  0      3      0
"""

POPULATED_SADB_OUTPUT = """\
HOST          NAME    ID    #VALS  #PEAK  #SLINKS
localhost     SADB    4096  4      8      0
"""

MULTI_SLOT_SADB_OUTPUT = """\
HOST          NAME    ID    #VALS  #PEAK  #SLINKS
localhost     SADB    4096  2      4      0
localhost     SADB    4097  1      2      0
"""

NO_SADB_OUTPUT = """\
HOST          NAME           ID    #VALS  #PEAK  #SLINKS
localhost     IKE_SA_table   8171  3      5      0
"""

VERBOSE_WITH_PEER_IP_OUTPUT = """\
HOST          NAME    ID    #VALS  #PEAK  #SLINKS
localhost     SADB    4096  2      4      0

  <SPI 0x1234abcd>
  peer IP: 203.0.113.50
  direction: inbound
  SPI 0x5678efab
  peer IP: 10.0.0.1
"""

DUPLICATE_SPI_OUTPUT = """\
HOST          NAME    ID    #VALS  #PEAK  #SLINKS
localhost     SADB    4096  2      4      0

  SPI: 0xabcd1234  peer: 203.0.113.50  type: ESP
  SPI: 0xabcd1234  peer: 10.0.0.1     type: ESP
"""


# ---------------------------------------------------------------------------
# Parser fixture
# ---------------------------------------------------------------------------

@pytest.fixture
def parser() -> SadbTableParser:
    return SadbTableParser()


# ---------------------------------------------------------------------------
# can_parse()
# ---------------------------------------------------------------------------

class TestCanParse:
    def test_recognizes_sadb_command(self, parser):
        assert parser.can_parse("fw tab -t SADB", "") is True

    def test_recognizes_sadb_with_flags(self, parser):
        assert parser.can_parse("fw tab -t SADB -s", "") is True
        assert parser.can_parse("fw tab -t SADB -u", "") is True
        assert parser.can_parse("fw tab -t SADB -f", "") is True

    def test_does_not_match_ike_sa_table(self, parser):
        assert parser.can_parse("fw tab -t IKE_SA_table", "") is False

    def test_does_not_match_unrelated(self, parser):
        assert parser.can_parse("cpstat fw", "") is False


# ---------------------------------------------------------------------------
# Empty SADB (Phase 2 negotiation failed — 0 SAs)
# ---------------------------------------------------------------------------

class TestEmptySadb:
    def test_phase2_present_false(self, parser):
        result = parser.parse(COMMAND, EMPTY_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert "ipsec.phase2_sa_present" in sig
        assert sig["ipsec.phase2_sa_present"].signal_value == "false"

    def test_phase2_count_zero(self, parser):
        result = parser.parse(COMMAND, EMPTY_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert "ipsec.phase2_sa_count" in sig
        assert sig["ipsec.phase2_sa_count"].signal_value == "0"

    def test_status_parsed(self, parser):
        result = parser.parse(COMMAND, EMPTY_SADB_OUTPUT)
        assert result.status == "parsed"

    def test_notes_mention_zero_sas(self, parser):
        result = parser.parse(COMMAND, EMPTY_SADB_OUTPUT)
        combined_notes = " ".join(result.notes).lower()
        assert "0" in combined_notes or "zero" in combined_notes or "not succeeded" in combined_notes

    def test_phase2_present_has_high_confidence(self, parser):
        result = parser.parse(COMMAND, EMPTY_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert sig["ipsec.phase2_sa_present"].confidence == "high"


# ---------------------------------------------------------------------------
# Populated SADB (Phase 2 active)
# ---------------------------------------------------------------------------

class TestPopulatedSadb:
    def test_phase2_present_true(self, parser):
        result = parser.parse(COMMAND, POPULATED_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert sig["ipsec.phase2_sa_present"].signal_value == "true"

    def test_phase2_count_correct(self, parser):
        result = parser.parse(COMMAND, POPULATED_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert sig["ipsec.phase2_sa_count"].signal_value == "4"

    def test_multi_slot_count_summed(self, parser):
        result = parser.parse(COMMAND, MULTI_SLOT_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        # 2 + 1 = 3 total SAs across two slots
        assert sig["ipsec.phase2_sa_count"].signal_value == "3"
        assert sig["ipsec.phase2_sa_present"].signal_value == "true"


# ---------------------------------------------------------------------------
# Verbose output with peer IPs
# ---------------------------------------------------------------------------

class TestVerboseWithPeerIps:
    def test_extracts_peer_ips(self, parser):
        result = parser.parse(VERBOSE_COMMAND, VERBOSE_WITH_PEER_IP_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert "ipsec.phase2_sa_peer_ips" in sig
        peer_ips_value = sig["ipsec.phase2_sa_peer_ips"].signal_value
        assert "203.0.113.50" in peer_ips_value
        assert "10.0.0.1" in peer_ips_value

    def test_no_duplicate_ips(self, parser):
        result = parser.parse(VERBOSE_COMMAND, VERBOSE_WITH_PEER_IP_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        if "ipsec.phase2_sa_peer_ips" in sig:
            ips = sig["ipsec.phase2_sa_peer_ips"].signal_value.split(",")
            assert len(ips) == len(set(ips)), f"Duplicate IPs found: {ips}"


# ---------------------------------------------------------------------------
# Duplicate SPI (enc domain overlap indicator)
# ---------------------------------------------------------------------------

class TestDuplicateSpi:
    def test_detects_overlap(self, parser):
        result = parser.parse(COMMAND, DUPLICATE_SPI_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert "ipsec.enc_domain_overlap" in sig, (
            f"Expected enc_domain_overlap signal. Signals: {list(sig.keys())}"
        )
        assert sig["ipsec.enc_domain_overlap"].signal_value == "true"

    def test_no_false_overlap_on_unique_spis(self, parser):
        result = parser.parse(COMMAND, POPULATED_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        # No duplicate SPIs in POPULATED_SADB_OUTPUT — should not flag overlap
        if "ipsec.enc_domain_overlap" in sig:
            assert sig["ipsec.enc_domain_overlap"].signal_value != "true"


# ---------------------------------------------------------------------------
# No SADB in output
# ---------------------------------------------------------------------------

class TestNoSadbOutput:
    def test_status_unparsed(self, parser):
        result = parser.parse(COMMAND, NO_SADB_OUTPUT)
        assert result.status == "unparsed"

    def test_no_signals(self, parser):
        result = parser.parse(COMMAND, NO_SADB_OUTPUT)
        assert len(result.signals) == 0


# ---------------------------------------------------------------------------
# Dispatcher registration (integration)
# ---------------------------------------------------------------------------

class TestDispatcherRegistration:
    def test_registered_as_inspect_phase2_state(self):
        """SadbTableParser must be registered under 'inspect_phase2_state' family."""
        from atl.parsers import registry
        import atl.parsers  # trigger all @register_command_family decorators
        family_info = registry.ParserRegistry.get_family_info("inspect_phase2_state")
        assert family_info is not None, "inspect_phase2_state not registered"
        assert family_info.parser_class == SadbTableParser

    def test_dispatcher_dispatches_sadb_command(self):
        from atl.parsers.dispatcher import ParserDispatcher
        import atl.parsers  # noqa: F401 — ensure registration
        dispatcher = ParserDispatcher()
        result = dispatcher.dispatch("fw tab -t SADB -s", EMPTY_SADB_OUTPUT)
        assert result.parser_name == "sadb_table"

    def test_safety_class_is_read_only(self):
        from atl.parsers import registry
        import atl.parsers  # noqa: F401
        family_info = registry.ParserRegistry.get_family_info("inspect_phase2_state")
        assert family_info is not None
        assert family_info.safety_class == "safe_read_only"


# ---------------------------------------------------------------------------
# Signal types and metadata
# ---------------------------------------------------------------------------

class TestSignalMetadata:
    def test_phase2_present_is_boolean_type(self, parser):
        result = parser.parse(COMMAND, POPULATED_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert sig["ipsec.phase2_sa_present"].value_type == "boolean"

    def test_phase2_count_is_numeric_type(self, parser):
        result = parser.parse(COMMAND, POPULATED_SADB_OUTPUT)
        sig = {s.signal_name: s for s in result.signals}
        assert sig["ipsec.phase2_sa_count"].value_type == "numeric"

    def test_extractor_is_parser_name(self, parser):
        result = parser.parse(COMMAND, POPULATED_SADB_OUTPUT)
        for sig in result.signals:
            assert sig.extractor == "sadb_table"
