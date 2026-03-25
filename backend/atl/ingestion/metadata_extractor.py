"""Session-level metadata extraction for ATL ingestion."""

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from atl.ingestion.segmenter import RawTurn


@dataclass
class ExtractedMetadata:
    product_version: Optional[str]      # e.g. "R81.10"
    deployment_mode: Optional[str]      # "standalone" or "distributed"
    peer_ip: Optional[str]              # peer IP if visible
    ike_version: Optional[str]          # "ikev1", "ikev2", or None
    hostnames: list[str]                # all unique hostnames seen
    has_management_prompts: bool        # True if SmartConsole/MDS prompts seen
    issue_mode: Optional[str] = None   # "tunnel_down", "traffic_failure", "intermittent", or None


class MetadataExtractor:
    """Extracts session-level metadata from transcript turns."""

    # Version patterns — tried in order, first match wins per text block
    VERSION_PATTERNS: list[str] = [
        # cpstat output: "Product version  Check Point Gaia R81.10"
        r'Product version\s+Check Point.*?(R\d+\.\d+)',
        # clish show version: "Product version R81.10"
        r'(?i)product version\s+(R\d+(?:\.\d+)?)',
        # fw ver: "This is Check Point's FireWall-1 module, version R81.10"
        r'(?i)version\s+(R\d+(?:\.\d+)?)',
        # Fallback — bare R## version string
        r'R(\d{2,}\.?\d*)',
    ]

    PEER_IP_PATTERNS: list[str] = [
        # IKE log patterns
        r'(?i)peer[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
        r'(?i)remote\s+peer[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
        # vpn tu tlist: "No tunnels found for peer 10.1.1.1"
        r'(?i)(?:for|with|to)\s+peer\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
        # IKE debug: "IKE: New Phase 1 - Initiator. Peer: 10.1.1.1"
        r'IKE:.*?Peer:\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})',
    ]

    # IKEv2 signal phrases
    _IKEv2_SIGNALS: list[str] = ['IKE_SA_INIT', 'IKE_AUTH', 'IKEv2', 'ikev2']
    # IKEv1 signal phrases
    _IKEv1_SIGNALS: list[str] = ['Main Mode', 'Aggressive Mode', 'IKEv1', 'ikev1', 'Phase 1']

    def __init__(self) -> None:
        self._version_res: list[re.Pattern[str]] = [
            re.compile(p) for p in self.VERSION_PATTERNS
        ]
        self._peer_ip_res: list[re.Pattern[str]] = [
            re.compile(p) for p in self.PEER_IP_PATTERNS
        ]
        self._tunnel_down_re = re.compile(
            r"(tunnel.*down|phase 1.*fail|phase 2.*fail|can.t fetch DP|"
            r"NO_PROPOSAL_CHOSEN|AUTHENTICATION_FAILED|SA.*deleted|"
            r"failed to fetch CRL|invalid certificate|negotiation.*failed)",
            re.IGNORECASE,
        )
        self._traffic_fail_re = re.compile(
            r"(fw monitor|zdebug drop|drop reason|traffic.*not.*match|"
            r"encryption domain mismatch|vpn tu tlist.*ESTABLISHED)",
            re.IGNORECASE,
        )
        self._intermittent_re = re.compile(
            r"(intermittent|flapping|drops.*randomly|sometimes.*down|"
            r"vpn.*unstable)",
            re.IGNORECASE,
        )

    def extract(self, turns: list["RawTurn"], raw_text: str) -> ExtractedMetadata:
        """Extract metadata from turns and raw text."""
        # Aggregate all searchable text from turns
        all_text_parts: list[str] = [raw_text]
        hostnames: list[str] = []
        has_management_prompts = False

        for turn in turns:
            all_text_parts.append(turn.raw_command)
            all_text_parts.append(turn.raw_output)
            if turn.host_identifier:
                hostnames.append(turn.host_identifier)
            if turn.device_role == 'management':
                has_management_prompts = True

        combined = '\n'.join(all_text_parts)

        product_version = self._detect_version(combined)
        peer_ip = self._detect_peer_ip(combined)
        ike_version = self._detect_ike_version(combined)

        # Deduplicate hostnames preserving first-seen order
        seen: set[str] = set()
        unique_hostnames: list[str] = []
        for h in hostnames:
            if h not in seen:
                seen.add(h)
                unique_hostnames.append(h)

        deployment_mode = 'distributed' if has_management_prompts else 'standalone'

        issue_mode = self._detect_issue_mode(combined)

        return ExtractedMetadata(
            product_version=product_version,
            deployment_mode=deployment_mode,
            peer_ip=peer_ip,
            ike_version=ike_version,
            hostnames=unique_hostnames,
            has_management_prompts=has_management_prompts,
            issue_mode=issue_mode,
        )

    def _detect_issue_mode(self, text: str) -> Optional[str]:
        tunnel_hits = len(self._tunnel_down_re.findall(text))
        traffic_hits = len(self._traffic_fail_re.findall(text))
        intermittent_hits = len(self._intermittent_re.findall(text))

        if intermittent_hits >= 1:
            return 'intermittent'
        if traffic_hits >= 2 and traffic_hits > tunnel_hits:
            return 'traffic_failure'
        if tunnel_hits >= 1:
            return 'tunnel_down'
        return None

    def _detect_version(self, text: str) -> Optional[str]:
        """Return the first product version string found in text."""
        for pattern in self._version_res:
            m = pattern.search(text)
            if m:
                raw = m.group(1)
                # Normalise to "R<major>.<minor>" format when possible
                if '.' not in raw:
                    return f'R{raw}'
                return f'R{raw}' if not raw.startswith('R') else raw
        return None

    def _detect_peer_ip(self, text: str) -> Optional[str]:
        """Return the most frequently occurring peer IP in text, or None."""
        counter: Counter[str] = Counter()
        for pattern in self._peer_ip_res:
            for m in pattern.finditer(text):
                counter[m.group(1)] += 1
        if not counter:
            return None
        return counter.most_common(1)[0][0]

    def _detect_ike_version(self, text: str) -> Optional[str]:
        """Detect IKE version from transcript content.

        IKEv2 signals: "IKE_SA_INIT", "IKE_AUTH", "IKEv2"
        IKEv1 signals: "Main Mode", "Aggressive Mode", "IKEv1", "Phase 1"
        Returns "ikev2", "ikev1", or None.
        """
        ikev2_hits = sum(1 for sig in self._IKEv2_SIGNALS if sig in text)
        ikev1_hits = sum(1 for sig in self._IKEv1_SIGNALS if sig in text)

        if ikev2_hits > 0 and ikev2_hits >= ikev1_hits:
            return 'ikev2'
        if ikev1_hits > 0:
            return 'ikev1'
        return None
