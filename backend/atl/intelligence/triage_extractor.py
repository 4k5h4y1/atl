"""
Natural Language Triage Extractor — deterministic extraction of triage fields
from free-form text descriptions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional

import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class ExtractedTriageFields:
    peer_ip: Optional[str] = None
    peer_ip_confidence: str = "low"

    issue_mode: Optional[str] = None          # tunnel_down, traffic_failure, intermittent
    issue_mode_confidence: str = "low"

    was_working_before: Optional[bool] = None
    was_working_before_confidence: str = "low"

    change_observed: Optional[bool] = None
    change_type: Optional[str] = None          # config, firmware, wan_link, device, other
    change_confidence: str = "low"

    ike_version: Optional[str] = None          # ikev1, ikev2
    ike_version_confidence: str = "low"

    product_version: Optional[str] = None
    product_version_confidence: str = "low"

    deployment_mode: Optional[str] = None      # standalone, distributed
    deployment_mode_confidence: str = "low"

    issue_start_approximate: Optional[str] = None

    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Compiled patterns
# ---------------------------------------------------------------------------

_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_PRIVATE_IP = re.compile(r"^(10\.|172\.(1[6-9]|2\d|3[01])\.|192\.168\.|127\.)")

_VERSION = re.compile(r"R8[0-9]\.?\d*", re.IGNORECASE)

# Issue mode
_TUNNEL_DOWN = re.compile(
    r"\b(tunnel\s*(is\s*)?(down|not\s*up|went\s*down|not\s+coming\s+up)|"
    r"can'?t\s+establish|cannot\s+establish|fail\s+to\s+establish|"
    r"phase\s*[12]\s*(is\s*)?(fail\w*|down|not\s+\w+|not\s+coming\s+up)|"
    r"IKE\s+(fail\w*|not)|no\s+SA|went\s+down|stopped\s*working|"
    r"VPN\s+(is\s+)?(down|not\s+up|fail\w*))\b",
    re.IGNORECASE,
)
_TRAFFIC_FAILURE = re.compile(
    r"\b(traffic\s+not\s+work|can'?t\s+ping|cannot\s+ping|"
    r"traffic\s+not\s+flow|tunnel\s+is\s+up\s+but|packets?\s+not|"
    r"not\s+passing\s+traffic)\b",
    re.IGNORECASE,
)
_INTERMITTENT = re.compile(
    r"\b(intermittent|keeps?\s+dropping|flapping|unstable|"
    r"periodic|randomly|random\s+disconnect)\b",
    re.IGNORECASE,
)

# was_working_before
_WAS_WORKING = re.compile(
    r"\b(was\s+working|used\s+to\s+work|worked\s+before|"
    r"stopped\s+working|went\s+down|broke\s+after|worked\s+fine)\b",
    re.IGNORECASE,
)
_NEVER_WORKED = re.compile(
    r"\b(never\s+worked|new\s+setup|just\s+config|first\s+time|"
    r"brand\s+new|newly\s+config)\b",
    re.IGNORECASE,
)

# Change type
_CHANGE_FIRMWARE = re.compile(
    r"\b(firmware|upgrade|update|patch|version\s+change|hotfix|jumbo)\b",
    re.IGNORECASE,
)
_CHANGE_CONFIG = re.compile(
    r"\b(config\s+change|policy\s+change|settings|modified|"
    r"changed\s+the\s+crypto|changed\s+the\s+config|reconfigur)\b",
    re.IGNORECASE,
)
_CHANGE_WAN = re.compile(
    r"\b(ISP|WAN|internet\s+link|link\s+change|failover|routing\s+change|"
    r"changed\s+ISP|new\s+ISP|line\s+moved)\b",
    re.IGNORECASE,
)
_CHANGE_DEVICE = re.compile(
    r"\b(replaced|new\s+device|hardware\s+change|RMA|swapped|new\s+firewall|new\s+gateway)\b",
    re.IGNORECASE,
)
_ANY_CHANGE = re.compile(
    r"\b(change|changed|update|updated|upgraded|replaced|moved|modified|reconfigured)\b",
    re.IGNORECASE,
)

# IKE version — IKEv1 patterns
_IKEV1 = re.compile(
    r"\b(IKEv1|IKE\s+v1|IKE\s+version\s+1|"
    r"ike\s+version\s+1|phase\s*1\s*/\s*phase\s*2)\b",
    re.IGNORECASE,
)
# IKEv2 patterns — explicit version mentions AND IKEv2-specific protocol keywords
# Note: bare "v2" not included (too broad — matches IPv2, v2.0, etc.)
_IKEV2 = re.compile(
    r"\b(IKEv2|IKE\s+v2|IKE\s+version\s+2|ike\s+version\s+2|"
    r"IKE2\b|ikev2\b|"
    r"IKE_SA_INIT|IKE_AUTH|CREATE_CHILD_SA|"
    r"AUTHENTICATION_FAILED|"
    r"version\s+2\s+(tunnel|vpn|ike|gateway))\b",
    re.IGNORECASE,
)

# Deployment
_DISTRIBUTED = re.compile(
    r"\b(SmartCenter|management\s+server|separate\s+management|"
    r"MDS|Multi.Domain|SmartDomain|distributed\s+(deployment|management|setup|mode))\b",
    re.IGNORECASE,
)
# "standalone" in "standalone gateway/firewall" refers to form factor, not management mode
# Only treat "standalone" as deployment_mode if it's in management context
_STANDALONE = re.compile(
    r"\b(standalone\s+(deployment|management|setup|mode)|stand.alone\s+(management|setup)|"
    r"no\s+management\s+server|single.box\s+management)\b",
    re.IGNORECASE,
)

# Time
_TIME_REFERENCE = re.compile(
    r"\b(this\s+morning|today|yesterday|last\s+(night|week|month)|"
    r"\d+\s+(hour|minute|day|week)s?\s+ago|since\s+\w+day)\b",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Extractor
# ---------------------------------------------------------------------------

class TriageExtractor:
    """Extract structured triage fields from free-form text."""

    def extract(self, text: str) -> ExtractedTriageFields:
        """Main entry point. Returns ExtractedTriageFields from any text."""
        result = ExtractedTriageFields()

        self._extract_peer_ip(text, result)
        self._extract_issue_mode(text, result)
        self._extract_was_working_before(text, result)
        self._extract_change_info(text, result)
        self._extract_ike_version(text, result)
        self._extract_product_version(text, result)
        self._extract_deployment_mode(text, result)
        self._extract_issue_start(text, result)

        logger.info(
            "triage_extracted",
            issue_mode=result.issue_mode,
            ike_version=result.ike_version,
            peer_ip=result.peer_ip,
            deployment_mode=result.deployment_mode,
        )

        return result

    def _extract_peer_ip(self, text: str, result: ExtractedTriageFields) -> None:
        all_ips = _IP.findall(text)
        if not all_ips:
            return
        non_private = [ip for ip in all_ips if not _PRIVATE_IP.match(ip)]
        private = [ip for ip in all_ips if _PRIVATE_IP.match(ip)]

        if len(non_private) == 1:
            result.peer_ip = non_private[0]
            result.peer_ip_confidence = "high"
            result.notes.append(f"Single non-private IP found: {non_private[0]}")
        elif len(non_private) > 1:
            result.peer_ip = non_private[0]
            result.peer_ip_confidence = "low"
            result.notes.append(f"Multiple non-private IPs found: {non_private} — using first")
        elif len(private) == 1:
            result.peer_ip = private[0]
            result.peer_ip_confidence = "medium"
            result.notes.append(f"Single private IP found: {private[0]}")
        elif len(private) > 1:
            result.peer_ip = private[0]
            result.peer_ip_confidence = "low"
            result.notes.append(f"Multiple private IPs found: {private} — using first")

    def _extract_issue_mode(self, text: str, result: ExtractedTriageFields) -> None:
        # Intermittent takes precedence over tunnel_down for ambiguous cases
        if _INTERMITTENT.search(text):
            result.issue_mode = "intermittent"
            result.issue_mode_confidence = "high"
        elif _TRAFFIC_FAILURE.search(text):
            result.issue_mode = "traffic_failure"
            result.issue_mode_confidence = "high"
        elif _TUNNEL_DOWN.search(text):
            result.issue_mode = "tunnel_down"
            result.issue_mode_confidence = "high"

    def _extract_was_working_before(self, text: str, result: ExtractedTriageFields) -> None:
        never = bool(_NEVER_WORKED.search(text))
        worked = bool(_WAS_WORKING.search(text))
        if never and not worked:
            result.was_working_before = False
            result.was_working_before_confidence = "high"
            result.notes.append("Detected 'never worked / new setup' phrasing")
        elif worked and not never:
            result.was_working_before = True
            result.was_working_before_confidence = "high"
            result.notes.append("Detected 'was working before' phrasing")
        elif worked and never:
            # Ambiguous — leave as None
            result.notes.append("Ambiguous: both 'was working' and 'never worked' patterns found")

    def _extract_change_info(self, text: str, result: ExtractedTriageFields) -> None:
        # Detect change type (high-confidence specific types first)
        if _CHANGE_FIRMWARE.search(text):
            result.change_observed = True
            result.change_type = "firmware"
            result.change_confidence = "high"
        elif _CHANGE_DEVICE.search(text):
            result.change_observed = True
            result.change_type = "device"
            result.change_confidence = "high"
        elif _CHANGE_WAN.search(text):
            result.change_observed = True
            result.change_type = "wan_link"
            result.change_confidence = "high"
        elif _CHANGE_CONFIG.search(text):
            result.change_observed = True
            result.change_type = "config"
            result.change_confidence = "high"
        elif _ANY_CHANGE.search(text):
            result.change_observed = True
            result.change_type = "other"
            result.change_confidence = "medium"

        # Explicit negation — only overrides if no high-confidence specific change was found
        # (handles "no changes on the remote side" without negating a local firmware upgrade)
        if result.change_confidence != "high":
            no_change = re.search(
                r"(no\s+change|nothing\s+changed|no\s+changes?|didn'?t\s+change)",
                text,
                re.IGNORECASE,
            )
            if no_change:
                result.change_observed = False
                result.change_type = None
                result.change_confidence = "high"

    def _extract_ike_version(self, text: str, result: ExtractedTriageFields) -> None:
        v2 = bool(_IKEV2.search(text))
        v1 = bool(_IKEV1.search(text))
        if v2 and not v1:
            result.ike_version = "ikev2"
            result.ike_version_confidence = "high"
        elif v1 and not v2:
            result.ike_version = "ikev1"
            result.ike_version_confidence = "high"
        elif v1 and v2:
            result.notes.append("Both IKEv1 and IKEv2 mentioned — ambiguous")

    def _extract_product_version(self, text: str, result: ExtractedTriageFields) -> None:
        m = _VERSION.search(text)
        if m:
            result.product_version = m.group(0)
            result.product_version_confidence = "high"

    def _extract_deployment_mode(self, text: str, result: ExtractedTriageFields) -> None:
        distributed = bool(_DISTRIBUTED.search(text))
        standalone = bool(_STANDALONE.search(text))
        if distributed and not standalone:
            result.deployment_mode = "distributed"
            result.deployment_mode_confidence = "high"
        elif standalone and not distributed:
            result.deployment_mode = "standalone"
            result.deployment_mode_confidence = "high"

    def _extract_issue_start(self, text: str, result: ExtractedTriageFields) -> None:
        m = _TIME_REFERENCE.search(text)
        if m:
            result.issue_start_approximate = m.group(0)
            result.notes.append(f"Issue start approximated from: '{m.group(0)}'")
