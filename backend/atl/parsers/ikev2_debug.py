"""Parser for `vpn debug ikeon` / IKEv2-specific debug output.

This parser handles the IKEv2 debug output format produced by:
  vpn debug ikeon          — enable IKE debug and collect output
  vpn debug trunc          — when output contains IKEv2-specific markers
  cat /var/log/vpnd.elg    — vpn daemon log (IKEv2 entries)

The key discrimination from the generic vpn_debug_trunc parser is:
- IKE_SA_INIT exchange detection (first IKEv2 exchange)
- IKE_AUTH exchange detection (second IKEv2 exchange — authentication)
- Contextual auth failure: AUTHENTICATION_FAILED inside IKE_AUTH context
- CHILD_SA establishment outcome after IKE_AUTH

Signals emitted:
  ike.ikev2_init_succeeded         boolean — IKE_SA_INIT completed successfully
  ike.ike_auth_exchange_reached    boolean — IKE_AUTH exchange was attempted
  ike.auth_failure_detected        boolean — AUTHENTICATION_FAILED in IKE_AUTH
  debug.auth_failed                boolean — auth failure pattern found anywhere
  ike.child_sa_established         boolean — CHILD_SA established after IKE_AUTH
  ike.peer_proposed_version        string  — "ikev1" or "ikev2" from negotiation log
  conn.peer_ip                     string  — peer IP from debug output
  ike.ikev2_indicator              boolean — output contains IKEv2 protocol markers
"""

from __future__ import annotations

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

# ---------------------------------------------------------------------------
# Compiled patterns
# ---------------------------------------------------------------------------

_P: dict[str, re.Pattern[str]] = {
    # IKEv2 exchange markers
    "ike_sa_init_sent": re.compile(
        r"IKE_SA_INIT\s+(?:request\s+)?sent|Sending\s+IKE_SA_INIT|IKE_SA_INIT.*initiating",
        re.IGNORECASE,
    ),
    "ike_sa_init_received": re.compile(
        r"IKE_SA_INIT\s+(?:response\s+)?received|Got\s+IKE_SA_INIT\s+response",
        re.IGNORECASE,
    ),
    "ike_sa_init_success": re.compile(
        r"IKE_SA_INIT\s+(?:succeeded|completed|successful)|IKE_SA_INIT.*OK",
        re.IGNORECASE,
    ),
    # IKE_AUTH exchange
    "ike_auth_sent": re.compile(
        r"IKE_AUTH\s+(?:request\s+)?sent|Sending\s+IKE_AUTH|IKE_AUTH.*initiating",
        re.IGNORECASE,
    ),
    "ike_auth_received": re.compile(
        r"IKE_AUTH\s+(?:response\s+)?received|Got\s+IKE_AUTH",
        re.IGNORECASE,
    ),
    # Authentication failure — specifically in IKE_AUTH context
    "auth_failed_notification": re.compile(
        r"AUTHENTICATION_FAILED|AUTH(?:ENTICATION)?[_\s]+FAIL(?:ED|URE)?",
        re.IGNORECASE,
    ),
    "invalid_id_information": re.compile(
        r"INVALID_ID_INFORMATION",
        re.IGNORECASE,
    ),
    "no_proposal_chosen": re.compile(
        r"NO_PROPOSAL_CHOSEN",
        re.IGNORECASE,
    ),
    # CHILD_SA (Phase 2 equivalent in IKEv2)
    "child_sa_established": re.compile(
        r"CHILD_SA\s+established|CHILD_SA.*created|CREATE_CHILD_SA.*succeeded",
        re.IGNORECASE,
    ),
    "child_sa_failed": re.compile(
        r"CHILD_SA\s+failed|CREATE_CHILD_SA.*failed|No\s+CHILD_SA",
        re.IGNORECASE,
    ),
    # IKEv2 indicator
    "ikev2_marker": re.compile(
        r"\bIKEv2\b|IKE[_\s]v2\b|version\s+2",
        re.IGNORECASE,
    ),
    # Peer IP
    "peer_ip": re.compile(
        r"[Pp]eer[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
        r"|with\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
        r"|from\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})",
    ),
    # Version negotiation
    "peer_version": re.compile(
        r"(?:peer|remote)\s+(?:is\s+)?(?:using\s+)?IKEv?(\d)",
        re.IGNORECASE,
    ),
    # PSK / certificate indicators
    "psk_auth": re.compile(r"\bPSK\b|Pre-Shared\s+Key|preshared", re.IGNORECASE),
    "cert_auth": re.compile(
        r"\bcertificate\b|cert\s+chain|\bPKI\b|RSA\s+signature|X\.509",
        re.IGNORECASE,
    ),
    # IKE_SA_INIT failure (not auth — proposal mismatch in SA_INIT)
    "sa_init_failed": re.compile(
        r"IKE_SA_INIT\s+failed|SA_INIT.*error|SA_INIT.*reject",
        re.IGNORECASE,
    ),
    # Phase/negotiation failed (generic)
    "negotiation_failed": re.compile(
        r"negotiation\s+(?:with\s+\S+\s+)?(?:FAILED|failed)",
        re.IGNORECASE,
    ),
}


# ---------------------------------------------------------------------------
# Helper: detect if IKE_AUTH context surrounds the auth failure
# ---------------------------------------------------------------------------

def _auth_failure_in_ike_auth_context(output: str) -> bool:
    """
    Return True if AUTHENTICATION_FAILED appears in proximity to IKE_AUTH
    exchange markers. Handles truncated output gracefully.

    Strategy: scan the output line-by-line. Once we see an IKE_AUTH marker,
    we set a "within IKE_AUTH" flag. If AUTHENTICATION_FAILED appears within
    10 lines of the last IKE_AUTH marker, return True.
    """
    if not output:
        return False

    lines = output.splitlines()
    last_ike_auth_line = -1
    WINDOW = 10  # lines of context

    for i, line in enumerate(lines):
        if _P["ike_auth_sent"].search(line) or _P["ike_auth_received"].search(line):
            last_ike_auth_line = i
        if _P["auth_failed_notification"].search(line) or _P["invalid_id_information"].search(line):
            if last_ike_auth_line >= 0 and (i - last_ike_auth_line) <= WINDOW:
                return True

    # Fallback: if IKE_AUTH markers are present AND auth failure is present anywhere,
    # contextual association is likely (handles reformatted/merged log output)
    has_ike_auth = bool(
        _P["ike_auth_sent"].search(output) or _P["ike_auth_received"].search(output)
    )
    has_auth_fail = bool(
        _P["auth_failed_notification"].search(output) or _P["invalid_id_information"].search(output)
    )
    return has_ike_auth and has_auth_fail


# ---------------------------------------------------------------------------
# Parser registration and class
# ---------------------------------------------------------------------------

@register_command_family(
    family="collect_ikev2_debug",
    patterns=[
        r"vpn\s+debug\s+ikeon",
        r"cat.*vpnd\.elg",
        r"grep.*vpnd\.elg",
        r"tail.*vpnd\.elg",
        r"vpn\s+debug\s+trunc.*ikev2",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="transient_debug_caution",
    description="Collect IKEv2 ikeon debug output and extract IKE_AUTH failure signals",
)
class IkeV2DebugParser(BaseParser):
    """Parser for IKEv2 vpn debug ikeon output."""

    name = "ikev2_debug"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        """Accept IKEv2-specific debug output."""
        cmd_lower = command.lower()
        # Match direct command names
        if "ikeon" in cmd_lower or "vpnd.elg" in cmd_lower:
            return True
        # Match output that has IKEv2-specific exchange markers
        if _P["ikev2_marker"].search(output) and (
            _P["ike_auth_sent"].search(output) or _P["ike_sa_init_sent"].search(output)
        ):
            return True
        return False

    def parse(  # noqa: PLR0912 (complex but deliberate — signal extraction)
        self, command: str, output: str, version: str = "unknown"
    ) -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # Guard against None/empty output (edge case robustness — R3)
        if not output or not output.strip():
            notes.append("Empty or blank output — no signals extracted")
            return ParseResult(
                signals=signals,
                status="unparsed",
                parser_name=self.name,
                parser_version=self.version,
                notes=notes,
            )

        # Truncation detection: if output looks truncated (ends mid-line or
        # contains explicit truncation marker), note it but still parse
        truncated = (
            "[truncated]" in output.lower()
            or "<truncated>" in output.lower()
            or "<debug output truncated>" in output.lower()
            or (len(output) > 200 and not output.rstrip().endswith((".", "\n", ")")))
        )
        if truncated:
            notes.append("Output appears truncated — signals extracted from available content")

        # ------------------------------------------------------------------
        # IKEv2 indicator
        # ------------------------------------------------------------------
        is_ikev2 = bool(_P["ikev2_marker"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="ike.ikev2_indicator",
                signal_value=str(is_ikev2).lower(),
                value_type="boolean",
                confidence="high" if is_ikev2 else "medium",
                extractor=self.name,
            )
        )

        # ------------------------------------------------------------------
        # IKE_SA_INIT exchange outcome
        # ------------------------------------------------------------------
        sa_init_sent = bool(_P["ike_sa_init_sent"].search(output))
        sa_init_received = bool(_P["ike_sa_init_received"].search(output))
        sa_init_explicit_ok = bool(_P["ike_sa_init_success"].search(output))
        sa_init_explicit_fail = bool(_P["sa_init_failed"].search(output))
        no_proposal = bool(_P["no_proposal_chosen"].search(output))

        # SA_INIT succeeded if:
        # - explicit success marker, OR
        # - both sent and received without explicit failure and without NO_PROPOSAL_CHOSEN
        sa_init_succeeded = (
            sa_init_explicit_ok
            or (sa_init_sent and sa_init_received and not sa_init_explicit_fail and not no_proposal)
        )

        signals.append(
            ExtractedSignal(
                signal_name="ike.ikev2_init_succeeded",
                signal_value=str(sa_init_succeeded).lower(),
                value_type="boolean",
                confidence="high" if (sa_init_explicit_ok or sa_init_explicit_fail) else "medium",
                extractor=self.name,
            )
        )

        if sa_init_succeeded:
            notes.append("IKE_SA_INIT exchange completed successfully")
        elif sa_init_sent and (sa_init_explicit_fail or no_proposal):
            notes.append("IKE_SA_INIT failed — NO_PROPOSAL_CHOSEN or explicit failure")

        # Emit NO_PROPOSAL_CHOSEN for init-phase proposal mismatch compatibility
        signals.append(
            ExtractedSignal(
                signal_name="debug.no_proposal_chosen",
                signal_value=str(no_proposal).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )
        if no_proposal:
            notes.append("NO_PROPOSAL_CHOSEN detected — proposal mismatch in IKE_SA_INIT")
            signals.append(
                ExtractedSignal(
                    signal_name="ike.proposal_mismatch_detected",
                    signal_value="true",
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )

        # ------------------------------------------------------------------
        # IKE_AUTH exchange reached
        # ------------------------------------------------------------------
        ike_auth_sent = bool(_P["ike_auth_sent"].search(output))
        ike_auth_received = bool(_P["ike_auth_received"].search(output))
        ike_auth_reached = ike_auth_sent or ike_auth_received

        signals.append(
            ExtractedSignal(
                signal_name="ike.ike_auth_exchange_reached",
                signal_value=str(ike_auth_reached).lower(),
                value_type="boolean",
                confidence="high" if ike_auth_reached else "medium",
                extractor=self.name,
            )
        )

        if ike_auth_reached:
            notes.append("IKE_AUTH exchange attempted")
            # If IKE_AUTH was reached, IKE_SA_INIT must have succeeded
            # (update with higher confidence if not already high)
            if not sa_init_succeeded:
                # IKE_AUTH reached implies SA_INIT OK — override with high confidence
                signals.append(
                    ExtractedSignal(
                        signal_name="ike.ikev2_init_succeeded",
                        signal_value="true",
                        value_type="boolean",
                        confidence="high",
                        extractor=self.name,
                    )
                )

        # ------------------------------------------------------------------
        # Authentication failure detection (primary IKEv2 auth signal)
        # ------------------------------------------------------------------
        auth_fail_raw = bool(
            _P["auth_failed_notification"].search(output)
            or _P["invalid_id_information"].search(output)
        )
        auth_fail_in_context = _auth_failure_in_ike_auth_context(output)

        # debug.auth_failed: any authentication failure pattern anywhere
        signals.append(
            ExtractedSignal(
                signal_name="debug.auth_failed",
                signal_value=str(auth_fail_raw).lower(),
                value_type="boolean",
                confidence="high" if auth_fail_raw else "medium",
                extractor=self.name,
            )
        )

        # ike.auth_failure_detected: contextual — only when in IKE_AUTH exchange
        signals.append(
            ExtractedSignal(
                signal_name="ike.auth_failure_detected",
                signal_value=str(auth_fail_in_context).lower(),
                value_type="boolean",
                confidence="high" if auth_fail_in_context else "medium",
                extractor=self.name,
            )
        )

        if auth_fail_in_context:
            notes.append(
                "AUTHENTICATION_FAILED detected in IKE_AUTH exchange context — "
                "strong evidence of IKEv2 auth failure"
            )
        elif auth_fail_raw:
            notes.append(
                "Authentication failure pattern found but not clearly in IKE_AUTH exchange"
            )

        # ------------------------------------------------------------------
        # CHILD_SA outcome
        # ------------------------------------------------------------------
        child_sa_ok = bool(_P["child_sa_established"].search(output))
        child_sa_fail = bool(_P["child_sa_failed"].search(output))

        child_sa_established = child_sa_ok and not child_sa_fail
        signals.append(
            ExtractedSignal(
                signal_name="ike.child_sa_established",
                signal_value=str(child_sa_established).lower(),
                value_type="boolean",
                confidence="high" if (child_sa_ok or child_sa_fail) else "low",
                extractor=self.name,
            )
        )

        if child_sa_ok:
            notes.append("CHILD_SA established")
        elif child_sa_fail:
            notes.append("CHILD_SA establishment failed")

        # ------------------------------------------------------------------
        # Peer IP
        # ------------------------------------------------------------------
        peer_match = _P["peer_ip"].search(output)
        if peer_match:
            peer_ip = next(g for g in peer_match.groups() if g is not None)
            signals.append(
                ExtractedSignal(
                    signal_name="conn.peer_ip",
                    signal_value=peer_ip,
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )

        # ------------------------------------------------------------------
        # Peer IKE version (from negotiation output)
        # ------------------------------------------------------------------
        peer_ver_match = _P["peer_version"].search(output)
        if peer_ver_match:
            peer_version = f"ikev{peer_ver_match.group(1)}"
            signals.append(
                ExtractedSignal(
                    signal_name="ike.peer_proposed_version",
                    signal_value=peer_version,
                    value_type="enum",
                    confidence="medium",
                    extractor=self.name,
                )
            )

        # ------------------------------------------------------------------
        # Auth method indicators
        # ------------------------------------------------------------------
        is_psk = bool(_P["psk_auth"].search(output))
        is_cert = bool(_P["cert_auth"].search(output))
        if is_psk and not is_cert:
            auth_method = "psk"
        elif is_cert and not is_psk:
            auth_method = "certificate"
        elif is_psk and is_cert:
            auth_method = "mixed"
        else:
            auth_method = "unknown"

        signals.append(
            ExtractedSignal(
                signal_name="ike.auth_method",
                signal_value=auth_method,
                value_type="enum",
                confidence="medium" if auth_method != "unknown" else "low",
                extractor=self.name,
            )
        )

        # ------------------------------------------------------------------
        # Negotiation failed (generic Phase 1 failed signal for compatibility)
        # ------------------------------------------------------------------
        negotiation_failed = bool(_P["negotiation_failed"].search(output))
        signals.append(
            ExtractedSignal(
                signal_name="ike.phase1_negotiation_failed",
                signal_value=str(negotiation_failed).lower(),
                value_type="boolean",
                confidence="high" if negotiation_failed else "medium",
                extractor=self.name,
            )
        )
        if negotiation_failed:
            notes.append("IKEv2 negotiation failure detected")

        # ------------------------------------------------------------------
        # Status determination
        # ------------------------------------------------------------------
        meaningful_signals = [
            s for s in signals
            if s.signal_value in ("true",)
            or (s.value_type == "string" and s.signal_value not in ("unknown", ""))
        ]

        if meaningful_signals:
            status = "parsed"
        elif signals:
            status = "partial"
        else:
            status = "unparsed"

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
