"""Tests for the VpnDebugTruncParser."""

import pytest

from atl.parsers.vpn_debug_trunc import VpnDebugTruncParser

COMMAND = "vpn debug trunc"


# ---------------------------------------------------------------------------
# Sample output fixtures
# ---------------------------------------------------------------------------

# From the spec — classic NO_PROPOSAL_CHOSEN failure
NO_PROPOSAL_OUTPUT = """\
IKE: New Phase 1 - Initiator. Peer: 10.1.1.1
IKE: My proposal: AES-256/SHA256/DH14/PSK/28800
IKE: Peer responded: NO_PROPOSAL_CHOSEN
IKE: Phase 1 negotiation with 10.1.1.1 failed
"""

AUTH_FAILED_OUTPUT = """\
IKE: New Phase 1 - Initiator. Peer: 192.168.1.50
IKE: My proposal: AES-128/SHA1/DH2/PSK/86400
IKE: AUTHENTICATION_FAILED received from peer
IKE: Phase 1 negotiation with 192.168.1.50 failed
"""

CERT_AUTH_OUTPUT = """\
IKE: New Phase 1 - Initiator. Peer: 10.2.3.4
IKE: Auth method: certificate (PKI)
IKE: cert chain loaded successfully
IKE: Phase 1 completed
"""

CLEAN_OUTPUT = """\
IKE: New Phase 1 - Initiator. Peer: 172.16.0.1
IKE: My proposal: AES-256/SHA256/DH14/PSK/28800
IKE: Phase 1 completed successfully
IKE: Phase 2 completed successfully
"""

PFS_MISMATCH_OUTPUT = """\
IKE: Phase 2 with Peer: 10.5.5.5
IKE: PFS mismatch detected - local PFS enabled, remote PFS disabled
IKE: Phase 2 negotiation with 10.5.5.5 failed
"""

NAT_T_OUTPUT = """\
IKE: Peer: 10.1.1.1
IKE: NAT-T detected, switching to UDP port 4500
IKE: NAT traversal enabled
"""

EMPTY_OUTPUT = ""


# ---------------------------------------------------------------------------
# NO_PROPOSAL_CHOSEN detection
# ---------------------------------------------------------------------------

class TestNoProposalChosen:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()
        self.result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)

    def test_proposal_mismatch_detected_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.proposal_mismatch_detected"
        )
        assert signal.signal_value == "true"
        assert signal.confidence == "high"

    def test_debug_no_proposal_chosen_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "debug.no_proposal_chosen"
        )
        assert signal.signal_value == "true"

    def test_proposal_mismatch_detail_extracted(self):
        signal = next(
            (s for s in self.result.signals if s.signal_name == "ike.proposal_mismatch_detail"),
            None,
        )
        assert signal is not None
        # Should contain the local proposal value
        assert "AES-256" in signal.signal_value or "NO_PROPOSAL_CHOSEN" in signal.signal_value

    def test_phase1_failed_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_negotiation_failed"
        )
        assert signal.signal_value == "true"

    def test_peer_ip_extracted(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "conn.peer_ip"
        )
        assert signal.signal_value == "10.1.1.1"

    def test_local_proposal_extracted(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.local_proposal"
        )
        assert signal.signal_value == "AES-256/SHA256/DH14/PSK/28800"

    def test_auth_failure_not_detected(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.auth_failure_detected"
        )
        assert signal.signal_value == "false"

    def test_notes_mention_no_proposal(self):
        assert any("NO_PROPOSAL_CHOSEN" in n for n in self.result.notes)


# ---------------------------------------------------------------------------
# Authentication failure detection
# ---------------------------------------------------------------------------

class TestAuthFailure:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()
        self.result = self.parser.parse(COMMAND, AUTH_FAILED_OUTPUT)

    def test_auth_failure_detected_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.auth_failure_detected"
        )
        assert signal.signal_value == "true"
        assert signal.confidence == "high"

    def test_proposal_mismatch_not_detected(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.proposal_mismatch_detected"
        )
        assert signal.signal_value == "false"

    def test_peer_ip_extracted(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "conn.peer_ip"
        )
        assert signal.signal_value == "192.168.1.50"

    def test_phase1_failed_is_true(self):
        signal = next(
            s for s in self.result.signals if s.signal_name == "ike.phase1_negotiation_failed"
        )
        assert signal.signal_value == "true"

    def test_notes_mention_auth_failure(self):
        assert any("auth" in n.lower() or "authentication" in n.lower() for n in self.result.notes)


# ---------------------------------------------------------------------------
# Peer IP extraction
# ---------------------------------------------------------------------------

class TestPeerIpExtraction:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()

    def test_peer_ip_from_no_proposal_output(self):
        result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "conn.peer_ip")
        assert signal.signal_value == "10.1.1.1"

    def test_peer_ip_from_auth_failed_output(self):
        result = self.parser.parse(COMMAND, AUTH_FAILED_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "conn.peer_ip")
        assert signal.signal_value == "192.168.1.50"

    def test_no_peer_ip_signal_when_none_present(self):
        result = self.parser.parse(COMMAND, EMPTY_OUTPUT)
        peer_signals = [s for s in result.signals if s.signal_name == "conn.peer_ip"]
        assert peer_signals == []


# ---------------------------------------------------------------------------
# Local proposal extraction
# ---------------------------------------------------------------------------

class TestLocalProposalExtraction:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()

    def test_proposal_extracted_correctly(self):
        result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)
        signal = next(
            (s for s in result.signals if s.signal_name == "ike.local_proposal"), None
        )
        assert signal is not None
        assert signal.signal_value == "AES-256/SHA256/DH14/PSK/28800"

    def test_proposal_confidence_is_high(self):
        result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ike.local_proposal")
        assert signal.confidence == "high"

    def test_no_proposal_signal_when_not_in_output(self):
        result = self.parser.parse(COMMAND, PFS_MISMATCH_OUTPUT)
        proposal_signals = [s for s in result.signals if s.signal_name == "ike.local_proposal"]
        assert proposal_signals == []


# ---------------------------------------------------------------------------
# Auth method detection
# ---------------------------------------------------------------------------

class TestAuthMethodDetection:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()

    def test_psk_detected(self):
        result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ike.auth_method")
        assert signal.signal_value == "psk"

    def test_certificate_detected(self):
        result = self.parser.parse(COMMAND, CERT_AUTH_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ike.auth_method")
        assert signal.signal_value == "certificate"

    def test_unknown_when_no_auth_keywords(self):
        result = self.parser.parse(COMMAND, PFS_MISMATCH_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ike.auth_method")
        assert signal.signal_value == "unknown"
        assert signal.confidence == "low"


# ---------------------------------------------------------------------------
# PFS mismatch detection
# ---------------------------------------------------------------------------

class TestPfsMismatch:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()

    def test_pfs_mismatch_detected(self):
        result = self.parser.parse(COMMAND, PFS_MISMATCH_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ipsec.pfs_mismatch_detected")
        assert signal.signal_value == "true"

    def test_pfs_mismatch_not_detected_in_clean_output(self):
        result = self.parser.parse(COMMAND, CLEAN_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ipsec.pfs_mismatch_detected")
        assert signal.signal_value == "false"


# ---------------------------------------------------------------------------
# NAT traversal detection
# ---------------------------------------------------------------------------

class TestNatTraversal:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()

    def test_nat_t_detected(self):
        result = self.parser.parse(COMMAND, NAT_T_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ike.nat_traversal_detected")
        assert signal.signal_value == "true"

    def test_nat_t_not_detected_in_clean(self):
        result = self.parser.parse(COMMAND, CLEAN_OUTPUT)
        signal = next(s for s in result.signals if s.signal_name == "ike.nat_traversal_detected")
        assert signal.signal_value == "false"


# ---------------------------------------------------------------------------
# General parser behavior
# ---------------------------------------------------------------------------

class TestGeneralBehavior:
    def setup_method(self):
        self.parser = VpnDebugTruncParser()

    def test_can_parse_vpn_debug_trunc(self):
        assert self.parser.can_parse("vpn debug trunc", "") is True

    def test_can_parse_vpn_debug_ikeon(self):
        assert self.parser.can_parse("vpn debug ikeon", "") is True

    def test_cannot_parse_unrelated_command(self):
        assert self.parser.can_parse("fw tab -t SADB -s", "") is False

    def test_parse_never_raises(self):
        # Even with garbage input, parse must return a ParseResult
        result = self.parser.parse("vpn debug trunc", "!@#$%^&*()")
        assert result is not None
        assert result.parser_name == "vpn_debug_trunc"

    def test_extractor_name_on_all_signals(self):
        result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)
        for signal in result.signals:
            assert signal.extractor == "vpn_debug_trunc"

    def test_result_has_parser_version(self):
        result = self.parser.parse(COMMAND, NO_PROPOSAL_OUTPUT)
        assert result.parser_version == "1.0"
