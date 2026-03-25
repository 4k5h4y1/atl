"""
Log type detector — determine the type of a raw log paste.

Returns one of:
  "iked_elg"    — IKE/VPN daemon bracket-format debug log (iked0.elg, vpnd.elg with iked prefix)
  "ikev2_trace" — IKEv2 XML structured trace (iked0.ikev2trace)
  "ikev1_trace" — IKEv1 packet debug (ike.elg, iked0.ikev1trace)
  "vpnd_elg"    — VPN daemon log (vpnd.elg, [vpnd ...] bracket prefix)
  "fw_monitor"  — fw monitor packet capture
  "zdebug_drop" — zdebug/drop logs
  "tcpdump"     — tcpdump output
  "unknown"     — unrecognised
"""

from __future__ import annotations

import re

# ── iked.elg / vpnd.elg patterns ──────────────────────────────────────────
_IKED_START = re.compile(r"IKE logging started")
_IKED_PACKET = re.compile(r"(process_packet|create_packet)\d+phase\d+:\s+peer:\s+\S+")
_IKED_FUNC = re.compile(r"(fwIsakmp_|debugIsakmpHdr|debugSAPayload)")
_IKED_BRACKETED = re.compile(r"\[IKE\]\s+(Initiating|Sending|Received|Phase|ERROR|Retrying)", re.IGNORECASE)
_IKED_KEYWORDS = re.compile(
    r"(NO_PROPOSAL_CHOSEN|AUTHENTICATION_FAILED|INVALID_ID_INFORMATION|"
    r"Phase 1 negotiation|Phase 2 negotiation|IKE_SA_INIT|IKE_AUTH|"
    r"Main Mode|Aggressive Mode)",
    re.IGNORECASE,
)
# [iked0 28630 4066193856]@hostname[14 Oct 15:42:14] — 2-digit or 4-digit year
_IKED_DAEMON = re.compile(r"^\[iked\d+\s+\d+", re.MULTILINE)
_IKED_DAEMON_FUNC = re.compile(r"(fwFetch|fwCRL|fwIsakmp|fwCRLCache)", re.IGNORECASE)

# ── ikev2trace XML patterns ────────────────────────────────────────────────
# Distinctive tags that ONLY appear in IKEv2 trace XML files
_IKV2T_EXCHANGE  = re.compile(r'<Exchange\s+serial=', re.IGNORECASE)
_IKV2T_PEER_IP   = re.compile(r'<peerIP>', re.IGNORECASE)
_IKV2T_STATUS    = re.compile(r'<final_status>', re.IGNORECASE)
_IKV2T_PAYLOAD   = re.compile(r'<Payload\s+Type=', re.IGNORECASE)
_IKV2T_CHILDSA   = re.compile(r'Type="Create Child SA"', re.IGNORECASE)
_IKV2T_IKE_AUTH  = re.compile(r'Type="IKE_AUTH"', re.IGNORECASE)

# ── ikev1trace / ike.elg patterns ─────────────────────────────────────────
_IKV1T_BEGIN     = re.compile(r"#{5}\s*BEGIN PACKET DEBUG\s*#{5}")
_IKV1T_PROCESS   = re.compile(r"process_packet\d+phase\d+:")
_IKV1T_INIT_COOK = re.compile(r"InitCookie:")
_IKV1T_DBG_SA    = re.compile(r"debugSAPayload:")
_IKV1T_PEER_NAME = re.compile(r"Peer Name:")

# ── vpnd.elg patterns (distinct from iked) ────────────────────────────────
_VPND_DAEMON     = re.compile(r"^\[vpnd\s+\d+", re.MULTILINE)
_VPND_MARKER     = re.compile(r"(VPN-1:|vpnd:|VPND\s|VPN-1 daemon)", re.IGNORECASE)
_VPND_CPTLS      = re.compile(r"\[CPTLS\]")
_VPND_STATUS     = re.compile(r"vpn_set_status|vpnd_report", re.IGNORECASE)

_FW_MONITOR = re.compile(r"\s[iIoO]:\s+\[")
_ZDEBUG = re.compile(r"(drop reason:|fw_log_drop|;drop)", re.IGNORECASE)
_TCPDUMP = re.compile(
    r"\d{2}:\d{2}:\d{2}\.\d+\s+IP\s+\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}"
    r"\s*[>.]\s*\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}"
)


def detect_log_type(content: str) -> str:
    """
    Detect which type of Check Point log file this content is from.

    Returns one of:
    "iked_elg", "ikev2_trace", "ikev1_trace", "vpnd_elg",
    "fw_monitor", "zdebug_drop", "tcpdump", "unknown"
    """
    scores: dict[str, int] = {
        "iked_elg":    0,
        "ikev2_trace": 0,
        "ikev1_trace": 0,
        "vpnd_elg":    0,
        "fw_monitor":  0,
        "zdebug_drop": 0,
        "tcpdump":     0,
    }

    # ── iked_elg scoring ──────────────────────────────────────────────────
    if _IKED_START.search(content):
        scores["iked_elg"] += 10
    scores["iked_elg"] += min(len(_IKED_PACKET.findall(content)) * 5, 10)
    scores["iked_elg"] += min(len(_IKED_FUNC.findall(content)), 3)
    scores["iked_elg"] += min(len(_IKED_BRACKETED.findall(content)), 5)
    scores["iked_elg"] += min(len(_IKED_KEYWORDS.findall(content)), 3)
    scores["iked_elg"] += min(len(_IKED_DAEMON.findall(content)) * 2, 10)
    scores["iked_elg"] += min(len(_IKED_DAEMON_FUNC.findall(content)), 5)

    # ── ikev2_trace scoring ───────────────────────────────────────────────
    # XML Exchange tag is highly distinctive — worth 8 points per match, cap 16
    scores["ikev2_trace"] += min(len(_IKV2T_EXCHANGE.findall(content)) * 8, 16)
    scores["ikev2_trace"] += min(len(_IKV2T_PEER_IP.findall(content)) * 3, 9)
    scores["ikev2_trace"] += min(len(_IKV2T_STATUS.findall(content)) * 4, 12)
    scores["ikev2_trace"] += min(len(_IKV2T_PAYLOAD.findall(content)) * 2, 6)
    scores["ikev2_trace"] += min(len(_IKV2T_CHILDSA.findall(content)) * 3, 6)
    scores["ikev2_trace"] += min(len(_IKV2T_IKE_AUTH.findall(content)) * 3, 6)

    # ── ikev1_trace scoring ───────────────────────────────────────────────
    scores["ikev1_trace"] += min(len(_IKV1T_BEGIN.findall(content)) * 5, 15)
    scores["ikev1_trace"] += min(len(_IKV1T_PROCESS.findall(content)) * 3, 9)
    scores["ikev1_trace"] += min(len(_IKV1T_INIT_COOK.findall(content)) * 4, 8)
    scores["ikev1_trace"] += min(len(_IKV1T_DBG_SA.findall(content)) * 2, 6)
    scores["ikev1_trace"] += min(len(_IKV1T_PEER_NAME.findall(content)) * 2, 4)

    # ── vpnd_elg scoring ─────────────────────────────────────────────────
    # [vpnd NN] bracket prefix is very distinctive
    scores["vpnd_elg"] += min(len(_VPND_DAEMON.findall(content)) * 3, 12)
    scores["vpnd_elg"] += min(len(_VPND_MARKER.findall(content)), 5)
    scores["vpnd_elg"] += min(len(_VPND_CPTLS.findall(content)) * 2, 6)
    scores["vpnd_elg"] += min(len(_VPND_STATUS.findall(content)) * 2, 4)

    # ── other formats ─────────────────────────────────────────────────────
    scores["fw_monitor"]  += len(_FW_MONITOR.findall(content))
    scores["zdebug_drop"] += len(_ZDEBUG.findall(content))
    scores["tcpdump"]     += len(_TCPDUMP.findall(content))

    best = max(scores, key=lambda k: scores[k])
    if scores[best] >= 3:
        return best
    return "unknown"
