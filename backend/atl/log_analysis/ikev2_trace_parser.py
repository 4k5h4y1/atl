"""
IKEv2 Trace Parser — extract diagnostic signals from Check Point ikev2trace XML files.

Check Point writes a structured XML trace alongside iked.elg:
  iked0.ikev2trace, iked1.ikev2trace (and rotated .0, .1, .2 ...)

Each <Exchange> record contains:
  - Exchange type (IKE_SA_INIT, IKE_AUTH, Create Child SA, Informational, DPD)
  - Direction (Initiator/Responder)
  - Peer IP and name
  - All IKEv2 payloads sent/received with full proposal/TS content
  - A <final_status> tag that explicitly says "success (final)" or "failure (final)"

This parser is the richest signal source for IKEv2 issues — especially:
  - Traffic Selector mismatches (encryption domain mismatch)
  - Proposal/algorithm mismatches
  - Authentication failures
  - Dead Peer Detection patterns
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Optional

import structlog

logger = structlog.get_logger(__name__)

# ---------------------------------------------------------------------------
# IKEv2 Notify error codes → signal names
# ---------------------------------------------------------------------------

NOTIFY_TO_SIGNAL: dict[str, str] = {
    "traffic selectors unacceptable": "ike.ts_mismatch",
    "ts_unacceptable": "ike.ts_mismatch",
    "no proposal chosen": "ike.proposal_mismatch",
    "no_proposal_chosen": "ike.proposal_mismatch",
    "authentication failed": "ike.auth_failure_detected",
    "authentication_failed": "ike.auth_failure_detected",
    "invalid ke payload": "ike.dh_mismatch",
    "invalid_ke_payload": "ike.dh_mismatch",
    "invalid syntax": "ike.invalid_syntax",
    "failed cp required": "ike.cp_mismatch",
    "failed_cp_required": "ike.cp_mismatch",
    "invalid id information": "ike.invalid_id",
    "invalid_id_information": "ike.invalid_id",
    "single_pair_required": "ike.ts_mismatch",
}

# Exchange types that indicate the IKEv2 main SAs
CHILD_SA_EXCHANGE_TYPES = {"create child sa", "child_sa", "create_child_sa"}

# ---------------------------------------------------------------------------
# Result types
# ---------------------------------------------------------------------------

@dataclass
class ExchangeRecord:
    serial: int
    exchange_type: str          # IKE_SA_INIT, IKE_AUTH, Create Child SA, Informational, DPD
    direction: str              # Initiator / Responder
    peer_ip: str
    peer_name: str
    status: str                 # success / failure / unknown
    notify_types: list[str]     # error/status payloads seen
    has_delete: bool            # Delete payload present
    traffic_selectors_i: list[str]  # initiator TS
    traffic_selectors_r: list[str]  # responder TS
    proposals: list[str]        # encryption proposals seen
    raw_xml: str = ""           # for debugging


@dataclass
class IKEv2TraceResult:
    """Aggregated result from parsing a full ikev2trace file."""
    exchanges: list[ExchangeRecord] = field(default_factory=list)
    signals: list[dict] = field(default_factory=list)    # ExtractedSignal-compatible dicts
    peer_ips: list[str] = field(default_factory=list)
    peer_names: list[str] = field(default_factory=list)
    total_exchanges: int = 0
    success_count: int = 0
    failure_count: int = 0
    detected_issues: list[str] = field(default_factory=list)
    dpd_count: int = 0
    child_sa_failures: int = 0


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class IKEv2TraceParser:
    """
    Parses Check Point IKEv2 XML trace files (iked0.ikev2trace).

    These files are NOT always valid XML — they may be fragments without
    a root element (just a stream of <Exchange> tags). The parser wraps
    the content in a synthetic root before parsing.
    """

    def parse(self, content: str, source_hint: str = "ikev2trace") -> IKEv2TraceResult:
        """
        Parse ikev2trace content. Returns IKEv2TraceResult with extracted signals.
        """
        result = IKEv2TraceResult()
        exchanges_xml = self._extract_exchanges(content)
        if not exchanges_xml:
            logger.debug("ikev2_trace_parser.no_exchanges_found")
            return result

        for ex_xml in exchanges_xml:
            try:
                record = self._parse_exchange(ex_xml)
                result.exchanges.append(record)
                result.total_exchanges += 1
                if record.status == "success":
                    result.success_count += 1
                elif record.status == "failure":
                    result.failure_count += 1
                if record.exchange_type.lower() in ("dpd", "informational") and not record.notify_types:
                    result.dpd_count += 1
                if record.exchange_type.lower() in CHILD_SA_EXCHANGE_TYPES and record.status == "failure":
                    result.child_sa_failures += 1
                if record.peer_ip and record.peer_ip not in result.peer_ips:
                    result.peer_ips.append(record.peer_ip)
                if record.peer_name and record.peer_name not in result.peer_names:
                    result.peer_names.append(record.peer_name)
            except Exception as exc:  # noqa: BLE001
                logger.debug("ikev2_trace_parser.exchange_parse_error", error=str(exc))

        result.signals = self._build_signals(result)
        result.detected_issues = self._build_issues(result)
        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_exchanges(self, content: str) -> list[str]:
        """Extract raw XML strings for each <Exchange> block."""
        # Try wrapping in a synthetic root to parse the whole file at once
        wrapped = f"<root>{content}</root>"
        try:
            root = ET.fromstring(wrapped)
            return [ET.tostring(ex, encoding="unicode") for ex in root.findall("Exchange")]
        except ET.ParseError:
            pass

        # Fallback: split on Exchange tags with regex (handles malformed XML)
        pattern = re.compile(r"<Exchange\b[^>]*>.*?</Exchange>", re.DOTALL | re.IGNORECASE)
        return [m.group(0) for m in pattern.finditer(content)]

    def _parse_exchange(self, xml_str: str) -> ExchangeRecord:
        """Parse a single <Exchange> element."""
        try:
            root = ET.fromstring(xml_str)
        except ET.ParseError:
            # Try cleaning common XML issues
            cleaned = re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;)", "&amp;", xml_str)
            root = ET.fromstring(cleaned)

        def _text(tag: str) -> str:
            el = root.find(f".//{tag}")
            return el.text.strip() if el is not None and el.text else ""

        # Exchange attributes
        serial_str = root.get("serial", "0")
        try:
            serial = int(serial_str)
        except ValueError:
            serial = 0

        exchange_type = root.get("Type", "") or _text("ExchangeType") or root.get("type", "")
        direction = root.get("Dir", "") or root.get("Direction", "")
        peer_ip = _text("peerIP") or root.get("Peer", "")
        peer_name = _text("peerdesc") or _text("peerName") or root.get("Peer", "")

        # Final status
        status_text = _text("final_status").lower()
        if "success" in status_text:
            status = "success"
        elif "failure" in status_text or "failed" in status_text:
            status = "failure"
        else:
            status = "unknown"

        # Collect all Payload types — look for Notify errors
        notify_types: list[str] = []
        has_delete = False
        for payload in root.findall(".//Payload"):
            p_type = (payload.get("Type", "") or "").lower()
            if p_type == "notify" or p_type == "n":
                notify_content = ET.tostring(payload, encoding="unicode")
                # Check for known error strings inside the payload
                for error_str in NOTIFY_TO_SIGNAL:
                    if error_str in notify_content.lower():
                        notify_types.append(error_str)
                # Also grab explicit Type child elements
                type_el = payload.find("Type")
                if type_el is not None and type_el.text:
                    notify_types.append(type_el.text.strip().lower())
            elif p_type in ("delete", "d"):
                has_delete = True

        # Traffic selectors
        ts_i: list[str] = []
        ts_r: list[str] = []
        for ts in root.findall(".//TSi//*") or []:
            if ts.text:
                ts_i.append(ts.text.strip())
        for ts in root.findall(".//TSr//*") or []:
            if ts.text:
                ts_r.append(ts.text.strip())

        # Proposals
        proposals: list[str] = []
        for prop in root.findall(".//Proposal") or []:
            encr_el = prop.find("encr")
            if encr_el is not None and encr_el.text:
                proposals.append(encr_el.text.strip())

        return ExchangeRecord(
            serial=serial,
            exchange_type=exchange_type,
            direction=direction,
            peer_ip=peer_ip,
            peer_name=peer_name,
            status=status,
            notify_types=list(dict.fromkeys(notify_types)),  # deduplicate, preserve order
            has_delete=has_delete,
            traffic_selectors_i=ts_i,
            traffic_selectors_r=ts_r,
            proposals=proposals,
        )

    def _build_signals(self, result: IKEv2TraceResult) -> list[dict]:
        """Convert aggregated exchange data into ATL-compatible signal dicts."""
        signals: list[dict] = []
        seen_signals: set[str] = set()

        def _add(name: str, value: str, confidence: str = "high") -> None:
            key = f"{name}:{value}"
            if key in seen_signals:
                return
            seen_signals.add(key)
            signals.append({
                "signal_name": name,
                "signal_value": value,
                "value_type": "string",
                "confidence": confidence,
                "extractor": "ikev2_trace_parser",
            })

        # Peer information
        for ip in result.peer_ips:
            _add("conn.peer_ip", ip)
        for name in result.peer_names:
            _add("conn.peer_name", name)

        # IKE version (presence of ikev2trace implies IKEv2)
        _add("ike.version", "ikev2")

        # Exchange counts
        if result.failure_count > 0:
            _add("ike.exchange_failure", "true")
        if result.child_sa_failures > 0:
            _add("ike.child_sa_failure", "true")

        # Notify-derived signals — scan all exchanges
        all_notifies: set[str] = set()
        for ex in result.exchanges:
            all_notifies.update(ex.notify_types)

        for notify_str in all_notifies:
            signal_name = NOTIFY_TO_SIGNAL.get(notify_str.lower())
            if signal_name:
                _add(signal_name, "true", "high")

        # Delete payloads (IKE SA teardown)
        deletes = [ex for ex in result.exchanges if ex.has_delete]
        if deletes:
            _add("ike.sa_deleted", "true", "medium")

        # DPD activity
        if result.dpd_count > 0:
            _add("ike.dpd_active", str(result.dpd_count), "medium")

        # Traffic selector details (from failures)
        for ex in result.exchanges:
            if ex.status == "failure" and ex.traffic_selectors_i:
                _add("ike.ts_initiator", ", ".join(ex.traffic_selectors_i[:2]), "medium")
            if ex.status == "failure" and ex.traffic_selectors_r:
                _add("ike.ts_responder", ", ".join(ex.traffic_selectors_r[:2]), "medium")

        return signals

    def _build_issues(self, result: IKEv2TraceResult) -> list[str]:
        """Generate human-readable detected issues from parsed data."""
        issues: list[str] = []

        # Check for TS mismatch
        all_notifies = set()
        for ex in result.exchanges:
            all_notifies.update(ex.notify_types)
        if any(n in all_notifies for n in ("traffic selectors unacceptable", "ts_unacceptable", "single_pair_required")):
            peers = ", ".join(result.peer_ips[:2]) or "unknown peer"
            issues.append(
                f"Traffic Selector (encryption domain) mismatch with {peers}. "
                "IKEv2 Create Child SA rejected — encryption domains don't match."
            )
        if any(n in all_notifies for n in ("no proposal chosen", "no_proposal_chosen")):
            issues.append("IKEv2 proposal mismatch — no matching encryption/integrity algorithm between peers.")
        if any(n in all_notifies for n in ("authentication failed", "authentication_failed")):
            issues.append("IKEv2 authentication failure — certificate or PSK mismatch.")
        if any(n in all_notifies for n in ("invalid ke payload", "invalid_ke_payload")):
            issues.append("IKEv2 DH group mismatch — peers proposed incompatible Diffie-Hellman groups.")

        if result.child_sa_failures > 0 and not issues:
            issues.append(
                f"IKEv2 Create Child SA failed {result.child_sa_failures} time(s). "
                "Check traffic selectors and encryption domain configuration."
            )

        return issues


# ---------------------------------------------------------------------------
# Module-level convenience function
# ---------------------------------------------------------------------------

def parse_ikev2_trace(content: str) -> IKEv2TraceResult:
    """Parse ikev2trace content and return structured result with signals."""
    return IKEv2TraceParser().parse(content)
