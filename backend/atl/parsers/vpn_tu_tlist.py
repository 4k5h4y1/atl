"""Parser for `vpn tu tlist` command output."""

import re
from collections import Counter

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family


@register_command_family(
    family="inspect_tunnel_list",
    patterns=[
        r"vpn\s+tu\s+tlist",
        r"vpn\s+tunnelutil",
        r"vpn\s+tu\b",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="safe_read_only",
    description="List active VPN tunnels and peer information",
)
class VpnTuTlistParser(BaseParser):
    name = "vpn_tu_tlist"
    version = "1.0"

    # "No tunnels found for peer X.X.X.X"
    _NO_TUNNELS_PEER = re.compile(
        r"No tunnels found for peer\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
    )
    # Peer IP lines in tunnel listing — typical format: "Peer: X.X.X.X" or standalone IP
    _PEER_IP_LINE = re.compile(
        r"[Pp]eer[:\s]+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
    )
    # Generic IP in tunnel section
    _ANY_IP = re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")
    _TUNNEL_START = re.compile(r"\*{3,}\s*Tunnels Information Start\s*\*{3,}", re.IGNORECASE)
    _TUNNEL_END = re.compile(r"\*{3,}\s*Tunnels Information End\s*\*{3,}", re.IGNORECASE)

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        return "vpn tu" in cmd_lower or "tunnelutil" in cmd_lower

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # Check for "no tunnels for peer X.X.X.X" pattern
        no_tunnel_match = self._NO_TUNNELS_PEER.search(output)
        if no_tunnel_match:
            peer_ip = no_tunnel_match.group(1)
            signals.append(
                ExtractedSignal(
                    signal_name="ike.tunnels_present",
                    signal_value="false",
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="ike.tunnel_count",
                    signal_value="0",
                    value_type="numeric",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="conn.peer_ip",
                    signal_value=peer_ip,
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="ike.peer_tunnel_found",
                    signal_value="false",
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )
            return ParseResult(
                signals=signals,
                status="parsed",
                parser_name=self.name,
                parser_version=self.version,
                notes=notes,
            )

        # Check for tunnel information section
        has_tunnel_section = bool(self._TUNNEL_START.search(output))

        if has_tunnel_section:
            # Extract peer IPs from tunnel listing section
            peer_ips: list[str] = self._PEER_IP_LINE.findall(output)

            # Count unique tunnels (approximate by unique peer IPs)
            unique_peers = list(dict.fromkeys(peer_ips))  # preserve order, deduplicate
            tunnel_count = len(peer_ips)  # raw peer mentions as proxy for tunnel count

            tunnels_present = tunnel_count > 0

            signals.append(
                ExtractedSignal(
                    signal_name="ike.tunnels_present",
                    signal_value=str(tunnels_present).lower(),
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="ike.tunnel_count",
                    signal_value=str(tunnel_count),
                    value_type="numeric",
                    confidence="medium",
                    extractor=self.name,
                )
            )

            if unique_peers:
                # Report first peer found
                signals.append(
                    ExtractedSignal(
                        signal_name="conn.peer_ip",
                        signal_value=unique_peers[0],
                        value_type="string",
                        confidence="medium",
                        extractor=self.name,
                    )
                )
                signals.append(
                    ExtractedSignal(
                        signal_name="ike.peer_tunnel_found",
                        signal_value="true",
                        value_type="boolean",
                        confidence="high",
                        extractor=self.name,
                    )
                )
            else:
                signals.append(
                    ExtractedSignal(
                        signal_name="ike.peer_tunnel_found",
                        signal_value="false",
                        value_type="boolean",
                        confidence="medium",
                        extractor=self.name,
                    )
                )
                notes.append("Tunnel section found but no peer IPs extracted")

            return ParseResult(
                signals=signals,
                status="parsed",
                parser_name=self.name,
                parser_version=self.version,
                notes=notes,
            )

        # No recognizable output pattern
        notes.append("No recognizable vpn tu tlist output pattern found")
        return ParseResult(
            signals=signals,
            status="unparsed",
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
