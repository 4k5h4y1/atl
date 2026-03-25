"""
Input Classifier — deterministic content-type detection for ATL.

Classifies incoming user content as one of:
  transcript, log_file, single_command_output, natural_language, mixed,
  config_snippet, unknown

Also detects: log subtype, version, peer IPs, IKE version, issue keywords.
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
class InputClassification:
    content_type: str
    # "transcript", "log_file", "single_command_output",
    # "natural_language", "mixed", "config_snippet", "unknown"

    log_type: Optional[str] = None
    # "iked_elg", "vpnd_elg", "fw_monitor", "tcpdump",
    # "zdebug_drop", "kernel_debug", "unknown_log"

    detected_command_family: Optional[str] = None
    detected_version: Optional[str] = None
    detected_peer_ip: Optional[str] = None
    detected_device_role: Optional[str] = None
    confidence: str = "low"
    needs_clarification: bool = False
    clarification_questions: list[str] = field(default_factory=list)
    extractable_triage_fields: dict = field(default_factory=dict)
    line_count: int = 0
    classification_notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Compiled patterns
# ---------------------------------------------------------------------------

# --- Transcript prompt patterns ---
_TRANSCRIPT_PROMPT = re.compile(
    r"^\[(?:Expert|admin|root)@[^\]]+\]#|^FW>\s|^SmartConsole>\s|^MDS>\s|"
    r"^[A-Za-z0-9_-]+#\s",
    re.MULTILINE,
)

# --- iked.elg patterns ---
_IKED_START = re.compile(r"IKE logging started", re.IGNORECASE)
_IKED_PACKET = re.compile(r"(process_packet|create_packet)\d+phase\d+:\s+peer:\s+\S+", re.IGNORECASE)
_IKED_FUNC = re.compile(r"(fwIsakmp_|debugIsakmpHdr|debugSAPayload|debugPropPayload)", re.IGNORECASE)
# Bracketed [IKE] timestamped format from raw grep/tail output (ISO timestamps + [IKE] markers)
_IKED_BRACKETED = re.compile(r"\[IKE\]\s+(Initiating|Sending|Received|Phase|ERROR|Retrying)", re.IGNORECASE)
# Strong IKE-specific keywords — any content with these is highly likely IKE debug
_IKED_KEYWORDS_STRONG = re.compile(
    r"(NO_PROPOSAL_CHOSEN|AUTHENTICATION_FAILED|INVALID_ID_INFORMATION"
    r"|IKE_SA_INIT|IKE_AUTH|Main Mode|Aggressive Mode|Phase 1 negotiation)",
    re.IGNORECASE,
)
# ISO timestamp with T separator — common in raw iked.elg / vpn debug output
_ISO_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", re.MULTILINE)

# --- vpnd.elg patterns ---
_VPND_MARKER = re.compile(
    r"(VPN-1:|vpnd:|VPND|VPN-1 daemon|vpn daemon)", re.IGNORECASE
)

# --- fw monitor patterns (per-interface direction markers) ---
_FW_MONITOR = re.compile(r"\s[iIoO]:\s+\[", )

# --- zdebug drop patterns ---
_ZDEBUG = re.compile(r"(drop reason:|fw_log_drop|;drop|DROP|fw_chain_inspection)", re.IGNORECASE)

# --- tcpdump patterns ---
_TCPDUMP = re.compile(
    r"\d{2}:\d{2}:\d{2}\.\d+\s+IP\s+\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"\s*[>.]\s*\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}"
)

# --- Generic timestamp log pattern (used to confirm it's a log file) ---
_TIMESTAMP_LOG = re.compile(
    r"^\d{4}-\d{2}-\d{2}[\sT]\d{2}:\d{2}:\d{2}|"  # ISO-ish (space or T separator)
    r"^\w{3}\s+\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}\s+\d{4}|"  # ctime
    r"Received:\s+\w{3}\s+\w{3}",  # iked.elg-style
    re.MULTILINE,
)

# --- Natural language detection helpers ---
_SENTENCE_END = re.compile(r"[.!?]\s+[A-Z]")
_NATURAL_WORDS = re.compile(
    r"\b(the|we|our|is|was|has|have|not|can|could|when|after|before|because|"
    r"what|how|why|which|where|who|does|do|are|should|would|please|help|"
    r"tell|show|explain|give|provide|check|verify|test|run|start|stop|"
    r"working|broken|failed|down|up|configured|connected|available|"
    r"tunnel|VPN|issue|problem|site|office|peer|router|firewall|worked|stopped|"
    r"never|always|intermittent|flapping|analysis|analyze|LLM|model|provider)\b",
    re.IGNORECASE,
)

# --- IP addresses ---
_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

# Private IP ranges (RFC1918 + loopback)
_PRIVATE_IP = re.compile(
    r"^(10\.|172\.(1[6-9]|2\d|3[01])\.|192\.168\.|127\.)"
)

# --- CP version ---
_VERSION = re.compile(r"R8[0-9]\.?\d*", re.IGNORECASE)

# --- IKE version indicators ---
_IKEV2_MARKER = re.compile(
    r"(IKEv2|IKE_SA_INIT|IKE_AUTH|CREATE_CHILD_SA|process_packet\dphase\d.*v2)", re.IGNORECASE
)
_IKEV1_MARKER = re.compile(
    r"(IKEv1|phase1|phase 1|process_packet\dphase1|Aggressive Mode|Main Mode)", re.IGNORECASE
)

# --- Issue keywords ---
_ISSUE_DOWN = re.compile(
    r"\b(down|not up|not established|went down|failed|fails|no SA|can't establish|cannot establish)\b",
    re.IGNORECASE,
)
_ISSUE_TRAFFIC = re.compile(
    r"\b(traffic not|can't ping|cannot ping|not flowing|packets.*drop|dropped|not passing)\b",
    re.IGNORECASE,
)
_ISSUE_INTERMITTENT = re.compile(
    r"\b(intermittent|flapping|drops|unstable|periodic|random|randomly|keeps dropping)\b",
    re.IGNORECASE,
)

# --- Known single-command output signatures ---
_COMMAND_SIGNATURES: list[tuple[str, str, re.Pattern]] = [
    # (command_family, description, pattern)
    ("inspect_tunnel_list", "vpn tu tlist",
     re.compile(r"Tunnels Information (Start|End)", re.IGNORECASE)),
    ("inspect_ike_sa", "vpn tu ikesa",
     re.compile(r"IKE SA.*Peer|Cookies.*Initiator", re.IGNORECASE)),
    ("collect_cpview", "cpview",
     re.compile(r"CPView|System\s+Uptime|Throughput", re.IGNORECASE)),
    ("inspect_route_table", "netstat -rn / ip route",
     re.compile(r"(Routing table|Destination\s+Gateway\s+Genmask|default.*UG)", re.IGNORECASE)),
    ("collect_zdebug", "zdebug drop",
     re.compile(r"drop reason:|fw_log_drop|;drop", re.IGNORECASE)),
    ("inspect_fw_monitor", "fw monitor",
     re.compile(r"[iIoO]:\s+\[", )),
]

# --- Config snippet ---
_CONFIG_PATTERN = re.compile(
    r"(crypto isakmp|crypto map|tunnel-group|group-policy|transform-set|"
    r"isakmp policy|access-list|nat|interface\s+\w)",
    re.IGNORECASE,
)

# --- Peer name from iked.elg ---
_PEER_NAME = re.compile(r"Peer Name:\s+(.+)")


# ---------------------------------------------------------------------------
# Classifier
# ---------------------------------------------------------------------------

class InputClassifier:
    """Classify any free-form input into a structured InputClassification."""

    def classify(self, content: str) -> InputClassification:
        """Main entry point. Returns an InputClassification for any string."""
        lines = content.splitlines()
        line_count = len(lines)
        notes: list[str] = []

        # Score each type
        transcript_score = self._score_transcript(content, notes)
        iked_score = self._score_iked(content, notes)
        vpnd_score = self._score_vpnd(content)
        fw_monitor_score = self._score_fw_monitor(content)
        zdebug_score = self._score_zdebug(content)
        tcpdump_score = self._score_tcpdump(content)
        natural_score = self._score_natural(content)

        # Determine content_type
        content_type, log_type, confidence = self._decide(
            transcript_score, iked_score, vpnd_score,
            fw_monitor_score, zdebug_score, tcpdump_score, natural_score,
            content, lines, notes,
        )

        # Extract triage fields from the content
        triage_fields = self._extract_triage_fields(content)

        # Peer IP
        peer_ip = self._best_peer_ip(content)

        # Version
        version_match = _VERSION.search(content)
        version = version_match.group(0) if version_match else None
        if version:
            triage_fields["product_version"] = version

        # Device role
        device_role = self._detect_device_role(content)

        # Command family for single_command_output
        command_family = None
        if content_type == "single_command_output":
            command_family = self._identify_command_family(content)

        # Clarification questions
        questions = self._clarification_questions(content_type, triage_fields, log_type)

        logger.info(
            "input_classified",
            content_type=content_type,
            log_type=log_type,
            confidence=confidence,
            line_count=line_count,
        )

        return InputClassification(
            content_type=content_type,
            log_type=log_type,
            detected_command_family=command_family,
            detected_version=version,
            detected_peer_ip=peer_ip,
            detected_device_role=device_role,
            confidence=confidence,
            needs_clarification=len(questions) > 0,
            clarification_questions=questions,
            extractable_triage_fields=triage_fields,
            line_count=line_count,
            classification_notes=notes,
        )

    # --- Scoring helpers ---

    def _score_transcript(self, content: str, notes: list[str]) -> int:
        matches = _TRANSCRIPT_PROMPT.findall(content)
        if matches:
            notes.append(f"Found {len(matches)} transcript prompt line(s)")
        return len(matches)

    def _score_iked(self, content: str, notes: list[str]) -> int:
        score = 0
        if _IKED_START.search(content):
            score += 10
            notes.append("Found 'IKE logging started' marker")
        packet_matches = _IKED_PACKET.findall(content)
        score += min(len(packet_matches), 5)  # cap contribution
        func_matches = _IKED_FUNC.findall(content)
        score += min(len(func_matches), 3)
        # Bracketed [IKE] format — raw grep/tail of iked.elg
        bracketed_matches = _IKED_BRACKETED.findall(content)
        if bracketed_matches:
            score += min(len(bracketed_matches), 5)
            notes.append(f"Found {len(bracketed_matches)} bracketed [IKE] log line(s)")
        # Strong IKE keywords — high signal even without structural markers
        keyword_matches = _IKED_KEYWORDS_STRONG.findall(content)
        if keyword_matches:
            score += min(len(keyword_matches), 3)
            notes.append(f"Found IKE keyword(s): {', '.join(set(keyword_matches[:3]))}")
        # ISO timestamp lines with IKE context
        if _ISO_TIMESTAMP.search(content) and (bracketed_matches or keyword_matches):
            score += 2
            notes.append("ISO-format timestamps with IKE content detected")
        return score

    def _score_vpnd(self, content: str) -> int:
        return len(_VPND_MARKER.findall(content))

    def _score_fw_monitor(self, content: str) -> int:
        return len(_FW_MONITOR.findall(content))

    def _score_zdebug(self, content: str) -> int:
        return len(_ZDEBUG.findall(content))

    def _score_tcpdump(self, content: str) -> int:
        return len(_TCPDUMP.findall(content))

    def _score_natural(self, content: str, notes: list[str] | None = None) -> int:
        if notes is None:
            notes = []
        word_matches = _NATURAL_WORDS.findall(content)
        score = min(len(word_matches), 10)
        if _SENTENCE_END.search(content):
            score += 3
        # Questions (ending with ?) are almost certainly natural language
        if "?" in content:
            score += 4
        if _IKED_PACKET.search(content) or _IKED_FUNC.search(content):
            score -= 5
        if _TRANSCRIPT_PROMPT.search(content):
            score -= 5
        return max(score, 0)

    # --- Decision logic ---

    def _decide(
        self,
        transcript_score: int,
        iked_score: int,
        vpnd_score: int,
        fw_monitor_score: int,
        zdebug_score: int,
        tcpdump_score: int,
        natural_score: int,
        content: str,
        lines: list[str],  # used for len() check below
        notes: list[str],
    ) -> tuple[str, Optional[str], str]:
        """Return (content_type, log_type, confidence)."""

        # --- Transcript ---
        if transcript_score >= 2:
            confidence = "high" if transcript_score >= 5 else "medium"
            notes.append(f"Transcript: {transcript_score} prompt lines detected")
            # Could still have log content mixed in
            if iked_score >= 3 or fw_monitor_score >= 2:
                notes.append("Mixed content detected (transcript + log)")
                return "mixed", None, "medium"
            return "transcript", None, confidence

        # --- Log files ---
        log_type, log_score = self._best_log_type(
            iked_score, vpnd_score, fw_monitor_score, zdebug_score, tcpdump_score
        )
        if log_score >= 3:
            confidence = "high" if log_score >= 8 else "medium"
            notes.append(f"Log file detected: {log_type} (score={log_score})")
            return "log_file", log_type, confidence

        # --- Single command output ---
        for _, desc, pattern in _COMMAND_SIGNATURES:
            if pattern.search(content):
                notes.append(f"Single command output detected: {desc}")
                return "single_command_output", None, "high"

        # Check if it looks like a log with timestamps but unknown type
        if _TIMESTAMP_LOG.search(content) and len(lines) > 5:
            notes.append("Timestamped log entries detected (type unknown)")
            return "log_file", "unknown_log", "medium"

        # --- Config snippet ---
        if _CONFIG_PATTERN.search(content):
            notes.append("Config snippet patterns detected")
            return "config_snippet", None, "medium"

        # --- Natural language ---
        if natural_score >= 5:
            notes.append(f"Natural language text detected (score={natural_score})")
            return "natural_language", None, "medium"

        # --- Mixed (has some natural language + some technical) ---
        if natural_score >= 3 and (iked_score >= 1 or log_score >= 1):
            return "mixed", log_type if log_score >= 1 else None, "low"

        return "unknown", None, "low"

    def _best_log_type(
        self,
        iked: int, vpnd: int, fw_mon: int, zdebug: int, tcpdump: int,
    ) -> tuple[str, int]:
        scores = {
            "iked_elg": iked,
            "vpnd_elg": vpnd,
            "fw_monitor": fw_mon,
            "zdebug_drop": zdebug,
            "tcpdump": tcpdump,
        }
        best = max(scores, key=lambda k: scores[k])
        return best, scores[best]

    # --- Field extractors ---

    def _best_peer_ip(self, content: str) -> Optional[str]:
        """Return the most likely peer IP: first non-private IP, or first IP found."""
        ips = _IP.findall(content)
        non_private = [ip for ip in ips if not _PRIVATE_IP.match(ip)]
        if non_private:
            return non_private[0]
        return ips[0] if ips else None

    def _detect_device_role(self, content: str) -> Optional[str]:
        if re.search(r"\[Expert@|FW>", content):
            return "gateway"
        if re.search(r"SmartConsole>|MDS>", content):
            return "management"
        return None

    def _identify_command_family(self, content: str) -> Optional[str]:
        for family, _, pattern in _COMMAND_SIGNATURES:
            if pattern.search(content):
                return family
        return None

    def _extract_triage_fields(self, content: str) -> dict:
        """Extract whatever triage fields can be determined from the content."""
        fields: dict = {}

        # IKE version
        if _IKEV2_MARKER.search(content):
            fields["ike_version"] = "ikev2"
        elif _IKEV1_MARKER.search(content):
            fields["ike_version"] = "ikev1"

        # Issue mode (best effort)
        if _ISSUE_DOWN.search(content):
            fields["issue_mode"] = "tunnel_down"
        elif _ISSUE_TRAFFIC.search(content):
            fields["issue_mode"] = "traffic_failure"
        elif _ISSUE_INTERMITTENT.search(content):
            fields["issue_mode"] = "intermittent"

        # Peer name (iked.elg specific)
        peer_name_match = _PEER_NAME.search(content)
        if peer_name_match:
            fields["peer_name"] = peer_name_match.group(1).strip()

        return fields

    def _clarification_questions(
        self,
        content_type: str,
        triage_fields: dict,
        log_type: Optional[str],
    ) -> list[str]:
        questions: list[str] = []
        if content_type == "unknown":
            questions.append(
                "What type of content is this? (transcript, log file, command output, description)"
            )
        if content_type == "log_file" and log_type == "unknown_log":
            questions.append(
                "What is the source of this log? (iked.elg, vpnd.elg, fw monitor output, zdebug)"
            )
        if content_type == "natural_language" and "peer_ip" not in triage_fields:
            questions.append("What is the peer IP address of the affected VPN tunnel?")
        return questions
