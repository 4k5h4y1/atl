"""Parser for `vpn debug trunc` / IKE debug output."""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

PATTERNS: dict[str, re.Pattern[str]] = {
    "no_proposal_chosen": re.compile(r"NO_PROPOSAL_CHOSEN", re.IGNORECASE),
    "auth_failed": re.compile(r"AUTHENTICATION_FAILED|INVALID_ID_INFORMATION", re.IGNORECASE),
    "peer_ip": re.compile(r"[Pp]eer[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"),
    "local_proposal": re.compile(r"[Mm]y proposal[:\s]+([A-Z0-9\-/]+)", re.IGNORECASE),
    "phase1_failed": re.compile(r"Phase 1 negotiation.*failed", re.IGNORECASE),
    "phase2_failed": re.compile(r"Phase 2 negotiation.*failed", re.IGNORECASE),
    "pfs_mismatch": re.compile(r"PFS mismatch|PFS.*not.*match", re.IGNORECASE),
    "nat_traversal": re.compile(r"NAT[-\s]T|NAT traversal", re.IGNORECASE),
    "psk_auth": re.compile(r"PSK|Pre-Shared Key|preshared", re.IGNORECASE),
    "cert_auth": re.compile(r"certificate|cert chain|PKI", re.IGNORECASE),
    "ikev2_init": re.compile(r"IKE_SA_INIT", re.IGNORECASE),
    "ikev2_auth": re.compile(r"IKE_AUTH", re.IGNORECASE),
    "ikev2_indicator": re.compile(r"IKEv2", re.IGNORECASE),
}


def _extract_signals_from_debug(
    output: str, extractor_name: str
) -> tuple[list[ExtractedSignal], list[str]]:
    """
    Shared signal extraction logic used by both vpn_debug_trunc and ike_debug_log parsers.
    Returns (signals, notes).
    """
    signals: list[ExtractedSignal] = []
    notes: list[str] = []

    # --- NO_PROPOSAL_CHOSEN ---
    no_proposal = bool(PATTERNS["no_proposal_chosen"].search(output))
    signals.append(
        ExtractedSignal(
            signal_name="ike.proposal_mismatch_detected",
            signal_value=str(no_proposal).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )
    signals.append(
        ExtractedSignal(
            signal_name="debug.no_proposal_chosen",
            signal_value=str(no_proposal).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )
    if no_proposal:
        notes.append("NO_PROPOSAL_CHOSEN detected in output")

    # --- Proposal mismatch detail ---
    if no_proposal:
        # Try to find local proposal line near the mismatch
        local_m = PATTERNS["local_proposal"].search(output)
        detail = local_m.group(1) if local_m else "NO_PROPOSAL_CHOSEN (no detail)"
        signals.append(
            ExtractedSignal(
                signal_name="ike.proposal_mismatch_detail",
                signal_value=detail,
                value_type="string",
                confidence="medium",
                extractor=extractor_name,
            )
        )

    # --- Auth failure ---
    auth_fail = bool(PATTERNS["auth_failed"].search(output))
    signals.append(
        ExtractedSignal(
            signal_name="ike.auth_failure_detected",
            signal_value=str(auth_fail).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )
    if auth_fail:
        notes.append("Authentication failure detected in output")

    # --- Auth method ---
    is_psk = bool(PATTERNS["psk_auth"].search(output))
    is_cert = bool(PATTERNS["cert_auth"].search(output))
    if is_psk and not is_cert:
        auth_method = "psk"
    elif is_cert and not is_psk:
        auth_method = "certificate"
    elif is_psk and is_cert:
        auth_method = "mixed"
        notes.append("Both PSK and certificate keywords found — ambiguous auth method")
    else:
        auth_method = "unknown"

    signals.append(
        ExtractedSignal(
            signal_name="ike.auth_method",
            signal_value=auth_method,
            value_type="enum",
            confidence="medium" if auth_method != "unknown" else "low",
            extractor=extractor_name,
        )
    )

    # --- Peer IP ---
    peer_match = PATTERNS["peer_ip"].search(output)
    if peer_match:
        signals.append(
            ExtractedSignal(
                signal_name="conn.peer_ip",
                signal_value=peer_match.group(1),
                value_type="string",
                confidence="high",
                extractor=extractor_name,
            )
        )

    # --- Local proposal ---
    local_proposal_match = PATTERNS["local_proposal"].search(output)
    if local_proposal_match:
        signals.append(
            ExtractedSignal(
                signal_name="ike.local_proposal",
                signal_value=local_proposal_match.group(1),
                value_type="string",
                confidence="high",
                extractor=extractor_name,
            )
        )

    # --- Phase 1 / 2 negotiation failed ---
    phase1_failed = bool(PATTERNS["phase1_failed"].search(output))
    signals.append(
        ExtractedSignal(
            signal_name="ike.phase1_negotiation_failed",
            signal_value=str(phase1_failed).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )
    if phase1_failed:
        notes.append("Phase 1 negotiation failure detected")

    phase2_failed = bool(PATTERNS["phase2_failed"].search(output))
    signals.append(
        ExtractedSignal(
            signal_name="ike.phase2_negotiation_failed",
            signal_value=str(phase2_failed).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )
    if phase2_failed:
        notes.append("Phase 2 negotiation failure detected")

    # --- IKE phase 1 round reached (IKEv2 specific: SA_INIT=1, AUTH=2) ---
    has_init = bool(PATTERNS["ikev2_init"].search(output))
    has_auth_exchange = bool(PATTERNS["ikev2_auth"].search(output))
    if has_auth_exchange:
        round_reached = 2
    elif has_init:
        round_reached = 1
    else:
        round_reached = 0

    if round_reached > 0:
        signals.append(
            ExtractedSignal(
                signal_name="ike.phase1_round_reached",
                signal_value=str(round_reached),
                value_type="numeric",
                confidence="medium",
                extractor=extractor_name,
            )
        )

    # --- PFS mismatch ---
    pfs_mismatch = bool(PATTERNS["pfs_mismatch"].search(output))
    signals.append(
        ExtractedSignal(
            signal_name="ipsec.pfs_mismatch_detected",
            signal_value=str(pfs_mismatch).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )
    if pfs_mismatch:
        notes.append("PFS mismatch detected")

    # --- NAT traversal ---
    nat_t = bool(PATTERNS["nat_traversal"].search(output))
    signals.append(
        ExtractedSignal(
            signal_name="ike.nat_traversal_detected",
            signal_value=str(nat_t).lower(),
            value_type="boolean",
            confidence="high",
            extractor=extractor_name,
        )
    )

    return signals, notes


@register_command_family(
    family="collect_ike_debug",
    patterns=[
        r"vpn\s+debug\s+trunc",
        r"vpn\s+debug\s+ikeon",
        r"cat.*iked\.elg",
        r"grep.*iked\.elg",
        r"tail.*iked\.elg",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="transient_debug_caution",
    description="Collect IKE debug output and extract failure signals",
)
class VpnDebugTruncParser(BaseParser):
    name = "vpn_debug_trunc"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        return (
            "vpn debug" in cmd_lower
            or "iked.elg" in cmd_lower
            or "vpn debug trunc" in cmd_lower
        )

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals, notes = _extract_signals_from_debug(output, self.name)

        # Determine status
        if signals:
            any_meaningful = any(
                s.signal_name
                not in {
                    "ike.proposal_mismatch_detected",
                    "debug.no_proposal_chosen",
                    "ike.auth_failure_detected",
                    "ike.phase1_negotiation_failed",
                    "ike.phase2_negotiation_failed",
                    "ipsec.pfs_mismatch_detected",
                    "ike.nat_traversal_detected",
                }
                or s.signal_value == "true"
                for s in signals
            )
            status = "parsed" if any_meaningful else "partial"
        else:
            status = "unparsed"

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
