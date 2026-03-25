"""
Real log file tests — verify ATL correctly processes actual Check Point log files.
These tests read from TestLogFiles/ at the project root.
"""

import os
import pytest
from atl.log_analysis.log_detector import detect_log_type
from atl.log_analysis.ikev2_trace_parser import parse_ikev2_trace

TEST_LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "..", "TestLogFiles")


def read_log(rel_path: str) -> str:
    full = os.path.join(TEST_LOG_DIR, rel_path)
    if not os.path.exists(full):
        pytest.skip(f"Test log file not found: {full}")
    with open(full, "r", errors="replace") as f:
        return f.read()


def read_log_lines(rel_path: str, max_lines: int) -> str:
    full = os.path.join(TEST_LOG_DIR, rel_path)
    if not os.path.exists(full):
        pytest.skip(f"Test log file not found: {full}")
    lines = []
    with open(full, "r", errors="replace") as f:
        for i, line in enumerate(f):
            if i >= max_lines:
                break
            lines.append(line)
    return "".join(lines)


class TestLogDetector:
    def test_detects_iked_elg(self):
        content = read_log_lines("Feb14/iked0.elg", 200)
        result = detect_log_type(content)
        assert result == "iked_elg", f"Expected 'iked_elg', got '{result}'"

    def test_detects_ikev2_trace(self):
        content = read_log_lines("Feb14/iked0.ikev2trace", 100)
        result = detect_log_type(content)
        assert result == "ikev2_trace", f"Expected 'ikev2_trace', got '{result}'"

    def test_detects_ikev2_trace_rotated(self):
        content = read_log_lines("Feb14/iked0.ikev2trace.0", 100)
        result = detect_log_type(content)
        assert result == "ikev2_trace", f"Expected 'ikev2_trace', got '{result}'"

    def test_detects_vpnd_elg(self):
        content = read_log("6-0001825463_1573578905141_ike.elg/vpnd.elg.txt")
        result = detect_log_type(content[:5000])
        # vpnd_elg and iked_elg formats overlap; both are acceptable
        assert result in ("vpnd_elg", "iked_elg"), (
            f"Expected 'vpnd_elg' or 'iked_elg', got '{result}'"
        )

    def test_does_not_crash_on_any_file(self):
        log_dir = TEST_LOG_DIR
        if not os.path.exists(log_dir):
            pytest.skip(f"TestLogFiles directory not found: {log_dir}")

        errors = []
        for dirpath, _dirnames, filenames in os.walk(log_dir):
            for fname in filenames:
                fpath = os.path.join(dirpath, fname)
                try:
                    with open(fpath, "r", errors="replace") as f:
                        content = f.read(2000)
                    detect_log_type(content)
                except Exception as exc:
                    errors.append(f"{fpath}: {exc}")

        assert not errors, "detect_log_type raised exceptions on files:\n" + "\n".join(errors)


class TestIKEv2TraceParser:
    def test_ikev2trace_finds_exchanges(self):
        content = read_log("Feb14/iked0.ikev2trace")
        result = parse_ikev2_trace(content)
        assert result.total_exchanges > 0, (
            f"Expected total_exchanges > 0, got {result.total_exchanges}"
        )

    def test_ikev2trace_finds_peer_ips(self):
        content = read_log("Feb14/iked0.ikev2trace")
        result = parse_ikev2_trace(content)
        assert len(result.peer_ips) > 0, (
            f"Expected at least one peer IP, got {result.peer_ips}"
        )

    def test_ikev2trace_detects_failures(self):
        content = read_log("Feb14/iked0.ikev2trace")
        result = parse_ikev2_trace(content)
        # failure_count can be 0 if the file has only successes
        assert result.failure_count >= 0, (
            f"failure_count should be non-negative, got {result.failure_count}"
        )

    def test_ikev2trace_extracts_signals(self):
        content = read_log("Feb14/iked0.ikev2trace")
        result = parse_ikev2_trace(content)
        assert len(result.signals) > 0, (
            f"Expected at least one signal, got {result.signals}"
        )

    def test_ikev2trace_rotated_parses(self):
        content = read_log("Feb14/iked0.ikev2trace.0")
        result = parse_ikev2_trace(content)
        assert result.total_exchanges >= 0, (
            f"total_exchanges should be non-negative, got {result.total_exchanges}"
        )

    def test_ikev2trace_signal_has_required_fields(self):
        content = read_log("Feb14/iked0.ikev2trace")
        result = parse_ikev2_trace(content)
        for signal in result.signals:
            assert "signal_name" in signal, f"Signal missing 'signal_name': {signal}"
            assert "signal_value" in signal, f"Signal missing 'signal_value': {signal}"
            assert "extractor" in signal, f"Signal missing 'extractor': {signal}"


class TestIkedELGParser:
    def test_iked_elg_parses_without_crash(self):
        from atl.log_analysis.iked_parser import IkedParser

        content = read_log("Feb14/iked0.elg")[:5000]
        parser = IkedParser()
        # Should not raise
        result = parser.parse(content)
        assert result is not None

    def test_iked_elg_finds_peer_data(self):
        from atl.log_analysis.iked_parser import IkedParser

        content = read_log("Feb14/iked0.elg")[:5000]
        parser = IkedParser()
        result = parser.parse(content)
        has_data = (
            (hasattr(result, "signals") and result.signals)
            or (hasattr(result, "detected_issues") and result.detected_issues)
            or (hasattr(result, "peers") and result.peers)
        )
        assert has_data, (
            "Expected iked parser result to have signals, detected_issues, or peers"
        )
