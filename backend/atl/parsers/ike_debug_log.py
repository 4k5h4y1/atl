"""Parser for grep/tail output from iked.elg / vpnd.elg log files.

Also handles raw pasted content from IKE debug logs (no shell prompt),
detected via content markers such as process_packet3phase / debugHashPayload.
"""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family
from atl.parsers.vpn_debug_trunc import _extract_signals_from_debug

# Markers present in raw Check Point IKE/VPN debug log content
_RAW_IKE_CONTENT_MARKERS = re.compile(
    r"process_packet3?phase[12]|debugHashPayload|ikemain\.|vpnmain\.|"
    r"IKE\s+debug\s+enabled|iked_elg|vpnd_elg",
    re.IGNORECASE,
)

# Phase activity signals from raw debug
_PHASE1_ACTIVE = re.compile(r"process_packet3?phase1|main.mode|MM_INIT", re.IGNORECASE)
_PHASE2_ACTIVE = re.compile(r"process_packet3?phase2|quick.mode|QM_INIT", re.IGNORECASE)
_PHASE1_COMPLETE = re.compile(r"phase.?1.*complet|SA\s+established.*phase.*1|IKE SA established", re.IGNORECASE)
_PHASE2_COMPLETE = re.compile(r"phase.?2.*complet|IPsec SA established|QM_IDLE", re.IGNORECASE)

# Hex peer IP from raw IKE debug: "peer: d9a35819" format
_HEX_PEER_IP = re.compile(r"\bpeer[:\s]+([0-9a-f]{8})\b", re.IGNORECASE)


def _hex_to_dotted(hex_str: str) -> str:
    """Convert 8-char hex IP (e.g. 'd9a35819') to dotted decimal ('217.163.88.25')."""
    try:
        val = int(hex_str, 16)
        return ".".join(str((val >> shift) & 0xFF) for shift in (24, 16, 8, 0))
    except ValueError:
        return hex_str


# Additional patterns specific to structured log file output
_LOG_PATTERNS: dict[str, re.Pattern[str]] = {
    "timestamp_entry": re.compile(
        r"^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}\s+IKE[:\s]", re.MULTILINE
    ),
    "key_exchange_failed": re.compile(r"Key Exchange failed|DH.*error|DH.*fail", re.IGNORECASE),
    "sa_established": re.compile(
        r"SA established|Phase \d+ completed|IKE_SA established", re.IGNORECASE
    ),
    "sa_deleted": re.compile(
        r"SA deleted|SA expired|deleting SA|SA removed", re.IGNORECASE
    ),
    "nat_t_detected": re.compile(r"NAT[-\s]T|NAT traversal|behind NAT", re.IGNORECASE),
    "cert_chain_issue": re.compile(
        r"certificate chain|cert chain|PKI|certificate verification|cert verify",
        re.IGNORECASE,
    ),
    "enc_domain_mismatch": re.compile(
        r"proxy ID|traffic selector|encryption domain mismatch|TS.*mismatch",
        re.IGNORECASE,
    ),
    "auth_failed": re.compile(r"AUTHENTICATION_FAILED|INVALID_ID_INFORMATION", re.IGNORECASE),
}


@register_command_family(
    family="inspect_debug_log",
    patterns=[
        r"grep.*\.(elg|log)",
        r"tail.*\.(elg|log)",
        r"cat.*\.(elg|log)",
        r"less.*\.(elg|log)",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="safe_read_only",
    description="Inspect IKE/VPN debug log files for failure signals",
)
class IkeDebugLogParser(BaseParser):
    name = "ike_debug_log"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        # Command-based: grep/tail/cat/less of .elg or .log files
        if any(ext in cmd_lower for ext in (".elg", ".log")) and any(
            cmd in cmd_lower for cmd in ("grep", "tail", "cat", "less")
        ):
            return True
        # Content-based: raw IKE debug log pasted without a shell prompt
        return bool(_RAW_IKE_CONTENT_MARKERS.search(output))

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        # Start with shared IKE debug signals
        signals, notes = _extract_signals_from_debug(output, self.name)

        # --- Raw IKE debug format: phase activity from process_packet3phase lines ---
        phase1_active = bool(_PHASE1_ACTIVE.search(output))
        phase2_active = bool(_PHASE2_ACTIVE.search(output))
        phase1_complete = bool(_PHASE1_COMPLETE.search(output))
        phase2_complete = bool(_PHASE2_COMPLETE.search(output))

        if phase1_active or phase2_active:
            # phase2 activity implies phase1 succeeded
            p1_status = "success" if (phase2_active or phase1_complete) else "in_progress"
            signals.append(ExtractedSignal(
                signal_name="ike.phase1_status",
                signal_value=p1_status,
                value_type="string",
                confidence="high",
                extractor=self.name,
            ))
            notes.append(f"Phase 1 status inferred from raw debug: {p1_status}")

        if phase2_active:
            p2_status = "success" if phase2_complete else "in_progress"
            signals.append(ExtractedSignal(
                signal_name="ike.phase2_status",
                signal_value=p2_status,
                value_type="string",
                confidence="high",
                extractor=self.name,
            ))
            notes.append(f"Phase 2 activity detected in raw debug: {p2_status}")

        # IKEv1 indicator: process_packet3phase format is IKEv1-specific
        if phase1_active or phase2_active:
            signals.append(ExtractedSignal(
                signal_name="ike.version",
                signal_value="ikev1",
                value_type="string",
                confidence="medium",
                extractor=self.name,
            ))

        # Hex peer IP: "peer: d9a35819" → dotted decimal
        hex_peer = _HEX_PEER_IP.search(output)
        if hex_peer:
            dotted = _hex_to_dotted(hex_peer.group(1))
            signals.append(ExtractedSignal(
                signal_name="conn.peer_ip",
                signal_value=dotted,
                value_type="string",
                confidence="high",
                extractor=self.name,
            ))
            notes.append(f"Peer IP from hex: {hex_peer.group(1)} → {dotted}")

        # --- Key exchange failed ---
        key_ex_failed = bool(_LOG_PATTERNS["key_exchange_failed"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.key_exchange_failed",
                signal_value=str(key_ex_failed).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )
        if key_ex_failed:
            notes.append("Key Exchange / DH failure detected in log")

        # --- SA established ---
        sa_established = bool(_LOG_PATTERNS["sa_established"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.sa_established",
                signal_value=str(sa_established).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )

        # --- SA deleted ---
        sa_deleted = bool(_LOG_PATTERNS["sa_deleted"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.sa_deleted",
                signal_value=str(sa_deleted).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )

        # --- NAT-T detected (log-specific signal) ---
        nat_t = bool(_LOG_PATTERNS["nat_t_detected"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.nat_t_detected",
                signal_value=str(nat_t).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )

        # --- Certificate chain issue ---
        cert_issue = bool(_LOG_PATTERNS["cert_chain_issue"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.cert_chain_issue",
                signal_value=str(cert_issue).lower(),
                value_type="boolean",
                confidence="medium",
                extractor=self.name,
            )
        )
        if cert_issue:
            notes.append("Certificate chain related log entries found")

        # --- Encryption domain / proxy ID mismatch ---
        enc_mismatch = bool(_LOG_PATTERNS["enc_domain_mismatch"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.enc_domain_mismatch",
                signal_value=str(enc_mismatch).lower(),
                value_type="boolean",
                confidence="medium",
                extractor=self.name,
            )
        )
        if enc_mismatch:
            notes.append("Encryption domain / proxy ID mismatch pattern found")

        # --- Auth failed (log-specific explicit signal) ---
        auth_failed = bool(_LOG_PATTERNS["auth_failed"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="debug.auth_failed",
                signal_value=str(auth_failed).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )

        # --- Detect timestamp-prefixed structured log entries ---
        has_structured = bool(_LOG_PATTERNS["timestamp_entry"].search(output))
        if has_structured:
            notes.append("Structured timestamp-prefixed log entries detected")

        status = "parsed" if signals else "unparsed"

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
