"""
Tests for the iked_parser — including the new bracketed [IKE] format support
added in Iteration 2.
"""
from __future__ import annotations

import pytest

from atl.log_analysis.iked_parser import IkedParser
from atl.log_analysis.log_detector import detect_log_type


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

CLASSIC_IKED_LOG = """\
process_packet1phase1: peer: c208fbcf ~~ Sat Jan 15 10:23:44 2024
##### BEGIN PACKET DEBUG #####
PeerIP: c208fbcf
Peer Name: Branch-Office-GW
NotifyType: 0x0000000e (no proposal chosen)
##### END PACKET DEBUG #####
"""

BRACKETED_IKED_LOG = """\
2024-01-15T10:23:44.001 [IKE] Initiating Main Mode negotiation with peer 203.0.113.50
2024-01-15T10:23:44.002 [IKE] Sending proposal: AES-256/SHA-256/DH-Group-2/PSK/86400s
2024-01-15T10:23:44.100 [IKE] Received response from peer 203.0.113.50
2024-01-15T10:23:44.101 [IKE] ERROR: NO_PROPOSAL_CHOSEN received from peer 203.0.113.50
2024-01-15T10:23:44.102 [IKE] Phase 1 negotiation FAILED for peer 203.0.113.50
2024-01-15T10:23:44.103 [IKE] Peer 203.0.113.50 rejected our proposal (no matching transform)
2024-01-15T10:23:44.200 [IKE] Retrying negotiation with peer 203.0.113.50 (attempt 2/3)
2024-01-15T10:23:45.001 [IKE] Sending proposal: AES-256/SHA-256/DH-Group-2/PSK/86400s
2024-01-15T10:23:45.102 [IKE] ERROR: NO_PROPOSAL_CHOSEN received from peer 203.0.113.50
2024-01-15T10:23:45.103 [IKE] Phase 1 negotiation FAILED for peer 203.0.113.50
2024-01-15T10:23:45.200 [IKE] Max retries reached for peer 203.0.113.50, giving up
"""

BRACKETED_AUTH_FAIL_LOG = """\
2024-01-15T11:00:00.001 [IKE] Initiating Main Mode negotiation with peer 10.10.20.1
2024-01-15T11:00:00.200 [IKE] ERROR: AUTHENTICATION_FAILED received from peer 10.10.20.1
2024-01-15T11:00:00.201 [IKE] Phase 1 negotiation FAILED for peer 10.10.20.1
"""

BRACKETED_SA_ESTABLISHED = """\
2024-01-15T12:00:00.001 [IKE] Initiating Main Mode negotiation with peer 172.16.0.1
2024-01-15T12:00:00.500 [IKE] SA established with peer 172.16.0.1
"""


# ---------------------------------------------------------------------------
# log_detector tests — bracketed format recognition
# ---------------------------------------------------------------------------

def test_detect_log_type_bracketed_no_proposal():
    """log_detector should recognize bracketed [IKE] log with NO_PROPOSAL_CHOSEN as iked_elg."""
    result = detect_log_type(BRACKETED_IKED_LOG)
    assert result == "iked_elg", (
        f"Expected 'iked_elg' for bracketed [IKE] log with NO_PROPOSAL_CHOSEN, got '{result}'"
    )


def test_detect_log_type_classic_iked():
    """log_detector should still recognize classic iked.elg packet format."""
    result = detect_log_type(CLASSIC_IKED_LOG)
    assert result == "iked_elg", (
        f"Expected 'iked_elg' for classic iked.elg format, got '{result}'"
    )


def test_detect_log_type_unknown_for_empty():
    """log_detector should return 'unknown' for empty content."""
    result = detect_log_type("")
    assert result == "unknown"


# ---------------------------------------------------------------------------
# iked_parser tests — classic format
# ---------------------------------------------------------------------------

def test_iked_parser_classic_detects_no_proposal():
    """IkedParser should detect no_proposal_chosen in classic packet debug format."""
    parser = IkedParser()
    summary = parser.parse(CLASSIC_IKED_LOG)

    signal_names = {s["signal_name"] for s in summary.signals}
    assert "ike.proposal_mismatch_detected" in signal_names, (
        f"Expected ike.proposal_mismatch_detected. Signals: {signal_names}"
    )

    # The proposal mismatch signal should be true
    for s in summary.signals:
        if s["signal_name"] == "ike.proposal_mismatch_detected":
            assert s["signal_value"] == "true", (
                f"Expected proposal_mismatch_detected=true, got {s['signal_value']}"
            )


def test_iked_parser_classic_detects_peer_ip():
    """IkedParser should convert hex peer IP to dotted notation for classic format."""
    parser = IkedParser()
    summary = parser.parse(CLASSIC_IKED_LOG)

    peer_signal = next(
        (s for s in summary.signals if s["signal_name"] == "conn.peer_ip"),
        None,
    )
    assert peer_signal is not None, "Expected conn.peer_ip signal"
    assert "." in peer_signal["signal_value"], (
        f"Expected dotted IP notation, got: {peer_signal['signal_value']}"
    )


# ---------------------------------------------------------------------------
# iked_parser tests — bracketed format (Iteration 2)
# ---------------------------------------------------------------------------

def test_iked_parser_bracketed_detects_proposal_mismatch():
    """
    IkedParser should detect NO_PROPOSAL_CHOSEN in the bracketed [IKE] timestamped format.

    This format appears in raw iked.elg pastes from TAC engineers who run
    `grep NO_PROPOSAL $FWDIR/log/iked.elg` or paste from SmartConsole log viewer.
    """
    parser = IkedParser()
    summary = parser.parse(BRACKETED_IKED_LOG)

    assert len(summary.signals) > 0, (
        "Expected signals to be extracted from bracketed [IKE] log. Got none."
    )

    signal_names = {s["signal_name"] for s in summary.signals}
    has_proposal_signal = (
        "ike.proposal_mismatch_detected" in signal_names
        or "debug.no_proposal_chosen" in signal_names
    )
    assert has_proposal_signal, (
        f"Expected proposal mismatch signal in bracketed log. Got: {signal_names}"
    )


def test_iked_parser_bracketed_detects_peer_ip():
    """IkedParser should extract the peer IP from bracketed [IKE] format."""
    parser = IkedParser()
    summary = parser.parse(BRACKETED_IKED_LOG)

    peer_signal = next(
        (s for s in summary.signals if s["signal_name"] == "conn.peer_ip"),
        None,
    )
    assert peer_signal is not None, (
        f"Expected conn.peer_ip signal from bracketed log. Signals: "
        f"{[s['signal_name'] for s in summary.signals]}"
    )
    assert "203.0.113.50" == peer_signal["signal_value"], (
        f"Expected peer IP 203.0.113.50, got: {peer_signal['signal_value']}"
    )


def test_iked_parser_bracketed_auth_failure():
    """IkedParser should detect AUTHENTICATION_FAILED in bracketed format."""
    parser = IkedParser()
    summary = parser.parse(BRACKETED_AUTH_FAIL_LOG)

    # The detected issues or signals should surface auth failure
    has_auth_signal = any(
        s["signal_name"] in ("ike.auth_failure_detected", "debug.auth_failed")
        and s["signal_value"] == "true"
        for s in summary.signals
    )
    # Also check detected_issues descriptions
    has_auth_issue = any(
        "auth" in issue.lower() or "failed" in issue.lower()
        for issue in summary.detected_issues
    )
    assert has_auth_signal or has_auth_issue, (
        f"Expected authentication failure detection. "
        f"signals={summary.signals}, issues={summary.detected_issues}"
    )


def test_iked_parser_bracketed_no_false_proposal_on_sa_established():
    """
    When SA is established in bracketed format, proposal_mismatch should NOT be set to true.
    """
    parser = IkedParser()
    summary = parser.parse(BRACKETED_SA_ESTABLISHED)

    for s in summary.signals:
        if s["signal_name"] == "ike.proposal_mismatch_detected":
            assert s["signal_value"] == "false", (
                f"Expected proposal_mismatch_detected=false when SA is established, "
                f"got {s['signal_value']}"
            )


def test_iked_parser_detected_issues_for_no_proposal():
    """IkedParser should surface a human-readable issue for NO_PROPOSAL_CHOSEN."""
    parser = IkedParser()
    summary = parser.parse(BRACKETED_IKED_LOG)

    assert len(summary.detected_issues) > 0, (
        "Expected at least one detected issue for NO_PROPOSAL_CHOSEN log"
    )

    # The issue should mention proposal or mismatch
    issue_text = " ".join(summary.detected_issues).lower()
    assert "proposal" in issue_text or "mismatch" in issue_text, (
        f"Expected 'proposal' or 'mismatch' in detected issues. Got: {summary.detected_issues}"
    )


def test_iked_parser_returns_phase1_sa_absent_on_failure():
    """
    When Phase 1 negotiation fails (NO_PROPOSAL_CHOSEN), phase1_sa_present should be false.
    """
    parser = IkedParser()
    summary = parser.parse(BRACKETED_IKED_LOG)

    phase1_sa = next(
        (s for s in summary.signals if s["signal_name"] == "ike.phase1_sa_present"),
        None,
    )
    if phase1_sa is not None:
        assert phase1_sa["signal_value"] == "false", (
            f"Expected phase1_sa_present=false for failed negotiation. "
            f"Got: {phase1_sa['signal_value']}"
        )
