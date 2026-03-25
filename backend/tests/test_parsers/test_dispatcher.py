"""Tests for ParserDispatcher — correct parser selection and fallback behaviour."""

import pytest

# Import atl.parsers to trigger all decorator registrations
import atl.parsers  # noqa: F401
from atl.parsers.dispatcher import ParserDispatcher
from atl.parsers.ike_sa_table import IkeSaTableParser
from atl.parsers.vpn_debug_trunc import VpnDebugTruncParser
from atl.parsers.vpn_tu_tlist import VpnTuTlistParser
from atl.parsers.cpview import CpviewParser
from atl.parsers.zdebug_drop import ZdebugDropParser
from atl.parsers.fw_monitor import FwMonitorParser
from atl.parsers.route_table import RouteTableParser
from atl.parsers.ike_debug_log import IkeDebugLogParser
from atl.parsers.generic_log import GenericLogParser


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def dispatcher():
    return ParserDispatcher()


# ---------------------------------------------------------------------------
# Parser selection via registry (family identification)
# ---------------------------------------------------------------------------

class TestRegistryDispatch:
    """Dispatcher should select the correct parser via registry when the command
    matches a known pattern."""

    def test_ike_sa_table_command_dispatched(self, dispatcher):
        result = dispatcher.dispatch(
            "fw tab -t IKE_SA_table -s",
            "HOST  NAME  ID  #VALS  #PEAK  #SLINKS\nlocalhost  IKE_SA_table  8171  2  4  0\n",
        )
        assert result.parser_name == "ike_sa_table"
        assert result.status == "parsed"

    def test_vpn_debug_trunc_dispatched(self, dispatcher):
        output = (
            "IKE: New Phase 1 - Initiator. Peer: 10.1.1.1\n"
            "IKE: My proposal: AES-256/SHA256/DH14/PSK/28800\n"
            "IKE: Peer responded: NO_PROPOSAL_CHOSEN\n"
            "IKE: Phase 1 negotiation with 10.1.1.1 failed\n"
        )
        result = dispatcher.dispatch("vpn debug trunc", output)
        assert result.parser_name == "vpn_debug_trunc"

    def test_vpn_tu_tlist_dispatched(self, dispatcher):
        output = "No tunnels found for peer 10.2.3.4"
        result = dispatcher.dispatch("vpn tu tlist", output)
        assert result.parser_name == "vpn_tu_tlist"

    def test_cpstat_os_dispatched(self, dispatcher):
        output = (
            "CPU    User(%)  System(%)  Idle(%)  Usage(%)\n"
            "  0       12        8        80       20\n"
        )
        result = dispatcher.dispatch("cpstat os -f multi_cpu", output)
        assert result.parser_name == "cpview"

    def test_zdebug_drop_dispatched(self, dispatcher):
        output = "fw_log_drop: drop reason: policy drop; conn 10.0.0.1->10.0.0.2"
        result = dispatcher.dispatch("fw ctl zdebug + drop", output)
        assert result.parser_name == "zdebug_drop"

    def test_fw_monitor_dispatched(self, dispatcher):
        output = "[i]: 10.1.1.1 -> 10.2.2.2\n[I]: 10.1.1.1 -> 10.2.2.2\n[o]: 10.1.1.1 -> 10.2.2.2\n"
        result = dispatcher.dispatch("fw monitor -e \"accept host(10.2.2.2);\"", output)
        assert result.parser_name == "fw_monitor"

    def test_ip_route_dispatched(self, dispatcher):
        output = "default via 192.168.1.1 dev eth0\n192.168.1.0/24 dev eth0\n"
        result = dispatcher.dispatch("ip route", output)
        assert result.parser_name == "route_table"

    def test_grep_elg_dispatched(self, dispatcher):
        """grep.*iked.elg matches collect_ike_debug first (it has an explicit pattern for it).
        Both collect_ike_debug (vpn_debug_trunc) and inspect_debug_log (ike_debug_log) share
        the same core signal-extraction logic; the registry returns whichever family registered
        its pattern first. Use a .log file to specifically target inspect_debug_log."""
        output = "IKE: Phase 1 negotiation with 10.1.1.1 failed\n"
        result = dispatcher.dispatch(
            "grep -i NO_PROPOSAL_CHOSEN $FWDIR/log/iked.elg | tail -20", output
        )
        # collect_ike_debug wins for iked.elg (explicit pattern in that family)
        assert result.parser_name in ("ike_debug_log", "vpn_debug_trunc")

    def test_grep_log_dispatched_to_debug_log_parser(self, dispatcher):
        """grep on a .log file (not .elg) should dispatch to inspect_debug_log."""
        output = "IKE: Phase 1 negotiation with 10.1.1.1 failed\n"
        result = dispatcher.dispatch(
            "grep NO_PROPOSAL_CHOSEN /var/log/vpnd.log | tail -20", output
        )
        assert result.parser_name == "ike_debug_log"


# ---------------------------------------------------------------------------
# Fallback to generic parser
# ---------------------------------------------------------------------------

class TestGenericFallback:
    """Unrecognized commands should fall back to GenericLogParser."""

    def test_unknown_command_falls_back_to_generic(self, dispatcher):
        result = dispatcher.dispatch("some_completely_unknown_command", "some output")
        assert result.parser_name == "generic_log"
        assert result.status == "unparsed"

    def test_generic_fallback_extracts_ips(self, dispatcher):
        result = dispatcher.dispatch(
            "unknown_command_xyz",
            "Connected to 10.99.88.77 at some point",
        )
        assert result.parser_name == "generic_log"
        ip_signals = [s for s in result.signals if s.signal_name == "conn.peer_ip"]
        assert len(ip_signals) == 1
        assert ip_signals[0].signal_value == "10.99.88.77"

    def test_empty_command_falls_back_to_generic(self, dispatcher):
        result = dispatcher.dispatch("", "")
        assert result.parser_name == "generic_log"

    def test_generic_fallback_never_raises(self, dispatcher):
        result = dispatcher.dispatch("????", "!@#$%^&*()")
        assert result is not None


# ---------------------------------------------------------------------------
# Dispatcher never raises
# ---------------------------------------------------------------------------

class TestDispatcherRobustness:
    """Dispatcher must always return a ParseResult, never raise."""

    def test_dispatch_with_none_like_output(self, dispatcher):
        result = dispatcher.dispatch("fw tab -t IKE_SA_table -s", "")
        assert result is not None

    def test_dispatch_with_very_long_output(self, dispatcher):
        long_output = "line of garbage\n" * 10_000
        result = dispatcher.dispatch("vpn debug trunc", long_output)
        assert result is not None

    def test_dispatch_result_always_has_parser_name(self, dispatcher):
        result = dispatcher.dispatch("anything", "anything")
        assert result.parser_name != ""

    def test_dispatch_result_always_has_status(self, dispatcher):
        valid_statuses = {"parsed", "partial", "unparsed", "unsupported"}
        result = dispatcher.dispatch("fw tab -t IKE_SA_table -s", "no IKE data here")
        assert result.status in valid_statuses


# ---------------------------------------------------------------------------
# Signal correctness through dispatcher
# ---------------------------------------------------------------------------

class TestSignalCorrectnessViaDispatcher:
    """Signals extracted by the selected parser should be correct end-to-end."""

    def test_ike_phase1_sa_present_false_via_dispatcher(self, dispatcher):
        output = "HOST  NAME  ID  #VALS  #PEAK  #SLINKS\nlocalhost  IKE_SA_table  8171  0  2  0\n"
        result = dispatcher.dispatch("fw tab -t IKE_SA_table -s", output)
        signal = next(
            (s for s in result.signals if s.signal_name == "ike.phase1_sa_present"), None
        )
        assert signal is not None
        assert signal.signal_value == "false"

    def test_ike_phase1_sa_present_true_via_dispatcher(self, dispatcher):
        output = "HOST  NAME  ID  #VALS  #PEAK  #SLINKS\nlocalhost  IKE_SA_table  8171  3  5  0\n"
        result = dispatcher.dispatch("fw tab -t IKE_SA_table -s", output)
        signal = next(
            (s for s in result.signals if s.signal_name == "ike.phase1_sa_present"), None
        )
        assert signal is not None
        assert signal.signal_value == "true"

    def test_no_proposal_chosen_via_dispatcher(self, dispatcher):
        output = (
            "IKE: Peer: 10.1.1.1\n"
            "IKE: My proposal: AES-256/SHA256/DH14/PSK/28800\n"
            "IKE: Peer responded: NO_PROPOSAL_CHOSEN\n"
        )
        result = dispatcher.dispatch("vpn debug trunc", output)
        signal = next(
            (s for s in result.signals if s.signal_name == "ike.proposal_mismatch_detected"), None
        )
        assert signal is not None
        assert signal.signal_value == "true"

    def test_no_tunnel_found_via_dispatcher(self, dispatcher):
        output = "No tunnels found for peer 10.5.6.7"
        result = dispatcher.dispatch("vpn tu tlist", output)
        tunnel_signal = next(
            (s for s in result.signals if s.signal_name == "ike.tunnels_present"), None
        )
        assert tunnel_signal is not None
        assert tunnel_signal.signal_value == "false"

    def test_ikev2_auth_failure_dispatched_to_ikev2_debug_parser(self, dispatcher):
        """IKEv2 auth failure output should extract auth_failure_detected signal.

        Note: The dispatcher routes by command name first (collect_ike_debug wins for
        'vpn debug ikeon' by registration order). IKEv2 content-based routing happens
        via can_parse() if the command isn't registry-matched. Either parser is valid
        as long as it produces the auth_failure_detected signal.
        """
        output = (
            "IKEv2: IKE_SA_INIT request sent to peer 203.0.113.5\n"
            "IKEv2: IKE_SA_INIT response received from peer 203.0.113.5\n"
            "IKEv2: IKE_SA_INIT exchange completed successfully\n"
            "IKEv2: IKE_AUTH request sent to 203.0.113.5\n"
            "IKEv2: AUTHENTICATION_FAILED received from peer 203.0.113.5\n"
        )
        result = dispatcher.dispatch("vpn debug ikeon", output)
        assert result.parser_name in ("ikev2_debug", "vpn_debug_trunc")
        auth_signal = next(
            (s for s in result.signals if s.signal_name == "ike.auth_failure_detected"), None
        )
        assert auth_signal is not None
        assert auth_signal.signal_value == "true"


# ---------------------------------------------------------------------------
# Edge case robustness (R3 — Iteration 7)
# ---------------------------------------------------------------------------

class TestDispatcherEdgeCases:
    """Dispatcher must be robust to None-like inputs, oversized inputs, and binary data."""

    def test_none_command_does_not_raise(self, dispatcher):
        result = dispatcher.dispatch(None, "some output")
        assert result is not None
        assert isinstance(result.signals, list)

    def test_none_output_does_not_raise(self, dispatcher):
        result = dispatcher.dispatch("vpn debug trunc", None)
        assert result is not None

    def test_both_none_does_not_raise(self, dispatcher):
        result = dispatcher.dispatch(None, None)
        assert result is not None

    def test_oversized_output_truncated_with_note(self, dispatcher):
        """Output over 512 KB must be truncated and a note added."""
        from atl.parsers.dispatcher import _MAX_OUTPUT_BYTES
        big_output = "A" * (_MAX_OUTPUT_BYTES + 1000)
        result = dispatcher.dispatch("vpn debug trunc", big_output)
        assert result is not None
        truncation_notes = [n for n in result.notes if "truncated" in n.lower()]
        assert truncation_notes, f"Expected truncation note, got notes: {result.notes}"

    def test_binary_like_output_does_not_raise(self, dispatcher):
        """Non-UTF8 or binary-looking content should not raise."""
        binary_like = "\x00\x01\x02\xff\xfe\xfd some text \x80"
        result = dispatcher.dispatch("some command", binary_like)
        assert result is not None

    def test_empty_string_command_and_output(self, dispatcher):
        result = dispatcher.dispatch("", "")
        assert result is not None
        assert result.parser_name == "generic_log"
