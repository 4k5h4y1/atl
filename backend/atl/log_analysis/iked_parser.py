"""
iked.elg parser — extract structured events and signals from a raw iked.elg paste.

Key outputs:
- Per-peer session summaries (phases seen, notify types, errors)
- Detected issues in human-readable form
- Signal list compatible with ATL's ExtractedSignal schema
"""

from __future__ import annotations

import re
import socket
from dataclasses import dataclass, field
from typing import Optional

import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Patterns
# ---------------------------------------------------------------------------

PATTERNS: dict[str, re.Pattern] = {
    "phase1_packet": re.compile(
        r"(process_packet|create_packet)(\d+)phase1:\s+peer:\s+(\S+)\s+~~\s+(.+)"
    ),
    "phase2_packet": re.compile(
        r"(process_packet|create_packet)(\d+)phase2:\s+peer:\s+(\S+)\s+~~\s+(.+)"
    ),
    "no_proposal_chosen": re.compile(
        r"(NotifyType:.*\(no proposal chosen\)|NO_PROPOSAL_CHOSEN)", re.IGNORECASE
    ),
    "invalid_certificate": re.compile(
        r"(NotifyType:.*\(invalid certificate\)|invalid certificate notify)", re.IGNORECASE
    ),
    "auth_failed": re.compile(
        r"(AUTHENTICATION_FAILED|authentication.failed|Auth.*failed)", re.IGNORECASE
    ),
    "invalid_id": re.compile(r"INVALID_ID_INFORMATION", re.IGNORECASE),
    "dh_error": re.compile(
        r"(DH.*error|Key Exchange.*failed|DH group mismatch)", re.IGNORECASE
    ),
    "peer_name": re.compile(r"Peer Name:\s+(.+)"),
    "peer_ip_header": re.compile(r"PeerIP:\s+([0-9a-f]+)", re.IGNORECASE),
    "peer_name_block": re.compile(r"Peer:\s+([0-9a-f]+)"),
    "sa_established": re.compile(
        r"(SA established|IKE.*SA.*established|Phase.*1.*completed)", re.IGNORECASE
    ),
    "sa_deleted": re.compile(
        r"(SA deleted|IKE.*SA.*deleted|delete.*SA)", re.IGNORECASE
    ),
    "notify_type": re.compile(r"NotifyType:\s+\S+\s+\S+\s+\((.+?)\)"),
    "proposal_sent": re.compile(
        r"(My proposal|Sent proposal|Proposal sent).*:(.*)", re.IGNORECASE
    ),
    "proposal_received": re.compile(
        r"(Peer proposal|Received proposal|Remote proposal).*:(.*)", re.IGNORECASE
    ),
    "timestamp_line": re.compile(
        r"(Received|Sent):\s+\w{3}\s+\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+\d{4}"
    ),
    # Bracketed format: "2024-01-15T10:23:44.001 [IKE] Initiating Main Mode...peer 203.0.113.50"
    "bracketed_peer_ip": re.compile(
        r"\[IKE\].*?peer\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", re.IGNORECASE
    ),
    "bracketed_phase1_failed": re.compile(
        r"\[IKE\].*?(Phase 1 negotiation FAILED|Phase 1.*failed)", re.IGNORECASE
    ),
    "bracketed_phase2_failed": re.compile(
        r"\[IKE\].*?(Phase 2 negotiation FAILED|Phase 2.*failed)", re.IGNORECASE
    ),
    # CRL / certificate validation patterns (bracketed iked daemon log format)
    "iked_daemon_line": re.compile(
        r"^\[iked\d+\s+\d+\s+\d+\]@(\w+)\[\d+\s+\w+\s+[\d:]+\]"
    ),
    "crl_fetch_failed": re.compile(
        r"(failed to fetch CRL|can.t fetch DP of type|fwFetchCRLDP_e_With_Reason: failed)",
        re.IGNORECASE,
    ),
    "crl_not_in_cache": re.compile(
        r"(was not found in.*cache|no crl.*fetch|CRL was not found in cache)",
        re.IGNORECASE,
    ),
    "crl_validating": re.compile(
        r"fwCRL_validateRevocationForCert",
        re.IGNORECASE,
    ),
    "crl_dp_ldap": re.compile(
        r"URI:\s+ldap://|can.t fetch DP of type 6",
        re.IGNORECASE,
    ),
    "crl_ca_name": re.compile(
        r"CN=([^,/]+(?:CA|SubCA|PKI)[^,/]*)",
        re.IGNORECASE,
    ),
    "iked_hostname": re.compile(
        r"\]@(\w+)\["
    ),
}

# iked.elg header block start
_PACKET_DEBUG_START = re.compile(r"##### BEGIN PACKET DEBUG #####")
_PACKET_DEBUG_END = re.compile(r"##### END PACKET DEBUG #####")


# ---------------------------------------------------------------------------
# Result dataclasses
# ---------------------------------------------------------------------------

@dataclass
class PeerSession:
    peer_ip_hex: str
    peer_ip_dotted: Optional[str]  # converted from hex
    peer_name: Optional[str] = None
    phase1_rounds_seen: list[int] = field(default_factory=list)
    phase2_rounds_seen: list[int] = field(default_factory=list)
    notify_types: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    sa_established: bool = False
    sa_deleted: bool = False
    timestamps: list[str] = field(default_factory=list)


@dataclass
class IkedLogSummary:
    peers: dict[str, PeerSession]  # keyed by peer_ip_hex
    total_lines: int
    time_range: Optional[tuple[str, str]]
    detected_issues: list[str]     # human-readable issue descriptions
    signals: list[dict]            # Signal-compatible dicts


# ---------------------------------------------------------------------------
# Hex IP conversion
# ---------------------------------------------------------------------------

def hex_to_dotted_ip(hex_str: str) -> Optional[str]:
    """Convert a hex-encoded IP like 'c208fbcf' to '194.8.251.207'."""
    try:
        clean = hex_str.strip().lower()
        if len(clean) != 8:
            return None
        raw = bytes.fromhex(clean)
        return socket.inet_ntoa(raw)
    except (ValueError, OSError):
        return None


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class IkedParser:
    """Parse raw iked.elg content into structured IkedLogSummary."""

    def _parse_daemon_format(self, lines: list[str]) -> list[dict]:
        """
        Parse the bracketed iked daemon log format:
        [iked0 28630 4066193856]@hostname[14 Oct 15:42:14][Module] function: message

        This format appears in raw iked.elg when pasted directly from the gateway.
        """
        signals: list[dict] = []

        daemon_line_count = sum(
            1 for line in lines if PATTERNS["iked_daemon_line"].match(line)
        )
        if daemon_line_count == 0:
            return []

        full_text = "\n".join(lines)

        hostname_match = PATTERNS["iked_hostname"].search(full_text)
        hostname = hostname_match.group(1) if hostname_match else None

        if PATTERNS["crl_validating"].search(full_text):
            signals.append({
                "signal_name": "ike.auth_method",
                "signal_value": "certificate",
                "value_type": "enum",
                "confidence": "high",
                "extractor": "iked_parser_daemon",
            })

        if PATTERNS["crl_fetch_failed"].search(full_text):
            signals.append({
                "signal_name": "debug.crl_fetch_failed",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser_daemon",
            })
            signals.append({
                "signal_name": "debug.cert_chain_issue",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser_daemon",
            })
            signals.append({
                "signal_name": "ike.auth_failure_detected",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "medium",
                "extractor": "iked_parser_daemon",
            })
            signals.append({
                "signal_name": "debug.auth_failed",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "medium",
                "extractor": "iked_parser_daemon",
            })

        if PATTERNS["crl_dp_ldap"].search(full_text):
            signals.append({
                "signal_name": "debug.crl_dp_type",
                "signal_value": "ldap",
                "value_type": "string",
                "confidence": "high",
                "extractor": "iked_parser_daemon",
            })

        ca_match = PATTERNS["crl_ca_name"].search(full_text)
        if ca_match:
            signals.append({
                "signal_name": "conn.ca_name",
                "signal_value": ca_match.group(1).strip(),
                "value_type": "string",
                "confidence": "high",
                "extractor": "iked_parser_daemon",
            })

        if hostname:
            signals.append({
                "signal_name": "conn.gateway_hostname",
                "signal_value": hostname,
                "value_type": "string",
                "confidence": "high",
                "extractor": "iked_parser_daemon",
            })

        return signals

    def parse(self, content: str) -> IkedLogSummary:
        lines = content.splitlines()
        daemon_signals = self._parse_daemon_format(lines)
        peers: dict[str, PeerSession] = {}
        all_timestamps: list[str] = []

        # ---- Phase 1 pass: scan for phase markers and packet debug blocks ----
        # Track current block context
        in_packet_block = False
        current_block_peer_hex: Optional[str] = None
        block_lines: list[str] = []

        i = 0
        while i < len(lines):
            line = lines[i]

            # Packet debug block start
            if _PACKET_DEBUG_START.search(line):
                in_packet_block = True
                current_block_peer_hex = None
                block_lines = []
                i += 1
                continue

            if _PACKET_DEBUG_END.search(line):
                in_packet_block = False
                block_lines = []
                i += 1
                continue

            if in_packet_block:
                block_lines.append(line)
                # Extract peer hex from block
                m = PATTERNS["peer_ip_header"].search(line)
                if m:
                    current_block_peer_hex = m.group(1).lower()
                # Extract peer name from block
                m_name = PATTERNS["peer_name"].search(line)
                if m_name and current_block_peer_hex:
                    peer = self._get_or_create_peer(peers, current_block_peer_hex)
                    peer.peer_name = m_name.group(1).strip()
                i += 1
                continue

            # Phase 1 packet marker
            m1 = PATTERNS["phase1_packet"].search(line)
            if m1:
                direction, round_num, peer_hex, timestamp = (
                    m1.group(1), int(m1.group(2)), m1.group(3).lower(), m1.group(4).strip()
                )
                peer = self._get_or_create_peer(peers, peer_hex)
                if round_num not in peer.phase1_rounds_seen:
                    peer.phase1_rounds_seen.append(round_num)
                peer.timestamps.append(timestamp)
                all_timestamps.append(timestamp)
                i += 1
                continue

            # Phase 2 packet marker
            m2 = PATTERNS["phase2_packet"].search(line)
            if m2:
                direction, round_num, peer_hex, timestamp = (
                    m2.group(1), int(m2.group(2)), m2.group(3).lower(), m2.group(4).strip()
                )
                peer = self._get_or_create_peer(peers, peer_hex)
                if round_num not in peer.phase2_rounds_seen:
                    peer.phase2_rounds_seen.append(round_num)
                peer.timestamps.append(timestamp)
                i += 1
                continue

            # Now attribute remaining events to the most recently seen peer
            # We need to track which peer we're "in context of" at any given line
            i += 1

        # ---- Phase 2 pass: extract notify types, errors, SA events ----
        # We need a per-section attribution approach.
        # Re-scan attributing lines to the nearest preceding phase marker.
        current_peer_hex: Optional[str] = None

        for line in lines:
            # Update current peer from phase markers
            m1 = PATTERNS["phase1_packet"].search(line)
            if m1:
                current_peer_hex = m1.group(3).lower()
                continue

            m2 = PATTERNS["phase2_packet"].search(line)
            if m2:
                current_peer_hex = m2.group(3).lower()
                continue

            # Update from packet debug block peer
            m_peer = PATTERNS["peer_ip_header"].search(line)
            if m_peer:
                candidate = m_peer.group(1).lower()
                if candidate in peers:
                    current_peer_hex = candidate
                continue

            if current_peer_hex is None:
                continue

            peer = peers.get(current_peer_hex)
            if peer is None:
                continue

            # NotifyType extraction
            m_notify = PATTERNS["notify_type"].search(line)
            if m_notify:
                notify_val = m_notify.group(1).strip().lower()
                if notify_val not in peer.notify_types:
                    peer.notify_types.append(notify_val)

            # Error patterns
            if PATTERNS["invalid_certificate"].search(line):
                if "invalid certificate notify received" not in peer.errors:
                    peer.errors.append("invalid certificate notify received")

            if PATTERNS["no_proposal_chosen"].search(line):
                if "no proposal chosen" not in peer.notify_types:
                    peer.notify_types.append("no proposal chosen")
                if "no proposal chosen" not in peer.errors:
                    peer.errors.append("no proposal chosen")

            if PATTERNS["auth_failed"].search(line):
                if "authentication failed" not in peer.errors:
                    peer.errors.append("authentication failed")

            if PATTERNS["invalid_id"].search(line):
                if "invalid id information" not in peer.errors:
                    peer.errors.append("invalid id information")

            if PATTERNS["dh_error"].search(line):
                if "dh/key exchange error" not in peer.errors:
                    peer.errors.append("dh/key exchange error")

            # SA events
            if PATTERNS["sa_established"].search(line):
                peer.sa_established = True

            if PATTERNS["sa_deleted"].search(line):
                peer.sa_deleted = True

        # ---- Bracketed-format fallback: parse [IKE] timestamped lines ----
        # These appear in raw grep/tail output from iked.elg and in vpn debug output.
        # Format: "2024-01-15T10:23:44.001 [IKE] Initiating Main Mode...peer 203.0.113.50"
        if not peers:
            bracketed_peers = self._parse_bracketed_format(lines)
            peers.update(bracketed_peers)

        # ---- Detect issues ----
        detected_issues = self._detect_issues(peers)

        # ---- Build signals ----
        signals = self._build_signals(peers)

        # ---- Time range ----
        time_range = None
        if all_timestamps:
            time_range = (all_timestamps[0], all_timestamps[-1])

        # Merge daemon-format signals with standard signals, deduplicating by name
        all_signals = daemon_signals + signals
        seen_names: set[str] = set()
        deduped_signals: list[dict] = []
        for sig in all_signals:
            if sig["signal_name"] not in seen_names:
                seen_names.add(sig["signal_name"])
                deduped_signals.append(sig)

        if daemon_signals:
            crl_failed = any(s["signal_name"] == "debug.crl_fetch_failed" for s in daemon_signals)
            if crl_failed:
                ca = next((s["signal_value"] for s in daemon_signals if s["signal_name"] == "conn.ca_name"), "unknown CA")
                gw = next((s["signal_value"] for s in daemon_signals if s["signal_name"] == "conn.gateway_hostname"), "unknown GW")
                detected_issues.insert(0,
                    f"Gateway {gw}: CRL fetch failure — cannot validate peer certificate. "
                    f"CRL Distribution Point for '{ca}' is unreachable (LDAP). "
                    f"This will cause IKEv1 Phase 1 certificate authentication to fail."
                )

        logger.info(
            "iked_parse_complete",
            peer_count=len(peers),
            total_lines=len(lines),
            detected_issues=detected_issues,
        )

        return IkedLogSummary(
            peers=peers,
            total_lines=len(lines),
            time_range=time_range,
            detected_issues=detected_issues,
            signals=deduped_signals,
        )

    def _parse_bracketed_format(self, lines: list[str]) -> dict[str, PeerSession]:
        """
        Parse the bracketed [IKE] timestamped format used in raw grep/tail output.

        Example:
          2024-01-15T10:23:44.001 [IKE] Initiating Main Mode negotiation with peer 203.0.113.50
          2024-01-15T10:23:44.101 [IKE] ERROR: NO_PROPOSAL_CHOSEN received from peer 203.0.113.50
          2024-01-15T10:23:44.102 [IKE] Phase 1 negotiation FAILED for peer 203.0.113.50

        This format is produced by Check Point's internal debug logger when engineers
        do grep/tail on the iked.elg file, or by the vpnd debug logger.
        """
        peers: dict[str, PeerSession] = {}  # keyed by dotted IP (used as "hex_ip" fallback)

        for line in lines:
            # Find peer IP from bracketed lines
            ip_match = PATTERNS["bracketed_peer_ip"].search(line)
            if not ip_match:
                continue

            peer_ip = ip_match.group(1)
            if peer_ip not in peers:
                peers[peer_ip] = PeerSession(
                    peer_ip_hex=peer_ip,  # store dotted as hex_ip placeholder
                    peer_ip_dotted=peer_ip,
                )
            peer = peers[peer_ip]

            # Check for NO_PROPOSAL_CHOSEN
            if PATTERNS["no_proposal_chosen"].search(line):
                if "no proposal chosen" not in peer.notify_types:
                    peer.notify_types.append("no proposal chosen")
                if "no proposal chosen" not in peer.errors:
                    peer.errors.append("no proposal chosen")

            # Check for authentication failure
            if PATTERNS["auth_failed"].search(line):
                if "authentication failed" not in peer.errors:
                    peer.errors.append("authentication failed")

            # Check for Phase 1 failure
            if PATTERNS["bracketed_phase1_failed"].search(line):
                peer.sa_established = False
                if not peer.phase1_rounds_seen:
                    peer.phase1_rounds_seen.append(1)  # at least 1 round seen

            # Check for Phase 2 failure
            if PATTERNS["bracketed_phase2_failed"].search(line):
                if not peer.phase2_rounds_seen:
                    peer.phase2_rounds_seen.append(1)

            # SA established
            if PATTERNS["sa_established"].search(line):
                peer.sa_established = True

            # SA deleted
            if PATTERNS["sa_deleted"].search(line):
                peer.sa_deleted = True

            # Phase 1 activity (initiating or sending)
            if re.search(r"\[IKE\]\s+(Initiating|Sending proposal)", line, re.IGNORECASE):
                if not peer.phase1_rounds_seen:
                    peer.phase1_rounds_seen.append(1)

        return peers

    def _get_or_create_peer(
        self, peers: dict[str, PeerSession], hex_ip: str
    ) -> PeerSession:
        if hex_ip not in peers:
            dotted = hex_to_dotted_ip(hex_ip)
            peers[hex_ip] = PeerSession(
                peer_ip_hex=hex_ip,
                peer_ip_dotted=dotted,
            )
        return peers[hex_ip]

    def _detect_issues(self, peers: dict[str, PeerSession]) -> list[str]:
        issues: list[str] = []

        for hex_ip, peer in peers.items():
            ip_label = peer.peer_ip_dotted or hex_ip
            name_label = f" ({peer.peer_name})" if peer.peer_name else ""
            prefix = f"Peer {ip_label}{name_label}"

            # Check if phase 1 completed (6 rounds) but cert failure
            max_phase1 = max(peer.phase1_rounds_seen) if peer.phase1_rounds_seen else 0
            max_phase2 = max(peer.phase2_rounds_seen) if peer.phase2_rounds_seen else 0

            if "invalid certificate" in peer.notify_types:
                rounds_desc = f"(Phase 1 through round {max_phase1})" if max_phase1 else ""
                issues.append(
                    f"{prefix}: Certificate authentication failure {rounds_desc}. "
                    f"'invalid certificate' notify received — likely expired cert, "
                    f"untrusted CA, or CRL unreachable."
                )
            elif "no proposal chosen" in peer.notify_types:
                issues.append(
                    f"{prefix}: IKE proposal mismatch. "
                    f"'no proposal chosen' — crypto parameters don't match the peer."
                )
            elif "invalid id information" in peer.errors:
                issues.append(
                    f"{prefix}: Invalid ID information received — "
                    f"gateway identity mismatch or PSK ID mismatch."
                )
            elif "authentication failed" in peer.errors:
                issues.append(
                    f"{prefix}: Authentication failure detected — "
                    f"PSK or certificate authentication rejected."
                )
            elif "dh/key exchange error" in peer.errors:
                issues.append(
                    f"{prefix}: DH/Key exchange failure — DH group mismatch or crypto error."
                )
            elif max_phase1 >= 6 and not peer.sa_established and not peer.errors:
                issues.append(
                    f"{prefix}: Phase 1 completed all 6 rounds but SA not established. "
                    f"Check for certificate or authentication issues."
                )
            elif max_phase1 > 0 and max_phase2 > 0:
                issues.append(
                    f"{prefix}: Phase 1 and Phase 2 negotiation activity seen "
                    f"(Phase 1 rounds: {sorted(peer.phase1_rounds_seen)}, "
                    f"Phase 2 rounds: {sorted(peer.phase2_rounds_seen)})."
                )
            elif max_phase1 > 0:
                issues.append(
                    f"{prefix}: Phase 1 negotiation in progress "
                    f"(rounds: {sorted(peer.phase1_rounds_seen)})."
                )

        return issues

    def _build_signals(self, peers: dict[str, PeerSession]) -> list[dict]:
        """Build Signal-compatible dicts from parsed peer sessions."""
        signals: list[dict] = []

        if not peers:
            return signals

        # Find the primary peer (most activity)
        primary_hex = max(
            peers,
            key=lambda h: (
                len(peers[h].phase1_rounds_seen)
                + len(peers[h].phase2_rounds_seen)
                + len(peers[h].errors)
            ),
        )
        primary = peers[primary_hex]

        # Peer IP
        if primary.peer_ip_dotted:
            signals.append({
                "signal_name": "conn.peer_ip",
                "signal_value": primary.peer_ip_dotted,
                "value_type": "string",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # IKE version: presence of phase1/phase2 patterns means IKEv1
        if primary.phase1_rounds_seen:
            signals.append({
                "signal_name": "debug.ike_version",
                "signal_value": "ikev1",
                "value_type": "enum",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # Phase 1 SA presence
        phase1_sa = primary.sa_established
        signals.append({
            "signal_name": "ike.phase1_sa_present",
            "signal_value": str(phase1_sa).lower(),
            "value_type": "boolean",
            "confidence": "high",
            "extractor": "iked_parser",
        })

        # Phase 2 presence
        if primary.phase2_rounds_seen:
            signals.append({
                "signal_name": "ike.phase2_activity",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # Certificate failure
        if "invalid certificate" in primary.notify_types:
            signals.append({
                "signal_name": "debug.cert_chain_issue",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })
            signals.append({
                "signal_name": "ike.auth_failure_detected",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })
            signals.append({
                "signal_name": "debug.auth_failed",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # Proposal mismatch
        if "no proposal chosen" in primary.notify_types:
            signals.append({
                "signal_name": "ike.proposal_mismatch_detected",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })
            # Also emit the canonical debug signal — this is what the knowledge
            # base expects as strong evidence for ikev1_phase1_proposal_mismatch
            signals.append({
                "signal_name": "debug.no_proposal_chosen",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # Auth method inference: cert-based if cert error seen
        if "invalid certificate" in primary.notify_types:
            signals.append({
                "signal_name": "ike.auth_method",
                "signal_value": "certificate",
                "value_type": "enum",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # SA deleted
        if primary.sa_deleted:
            signals.append({
                "signal_name": "debug.sa_deleted",
                "signal_value": "true",
                "value_type": "boolean",
                "confidence": "high",
                "extractor": "iked_parser",
            })

        # Tunnel count: if no SA established and errors, tunnel_count = 0
        if not primary.sa_established and primary.errors:
            signals.append({
                "signal_name": "ike.tunnel_count",
                "signal_value": "0",
                "value_type": "numeric",
                "confidence": "medium",
                "extractor": "iked_parser",
            })
            signals.append({
                "signal_name": "ike.tunnels_present",
                "signal_value": "false",
                "value_type": "boolean",
                "confidence": "medium",
                "extractor": "iked_parser",
            })

        return signals
