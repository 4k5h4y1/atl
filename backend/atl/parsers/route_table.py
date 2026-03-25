"""Parser for `ip route` and `clish -c "show route"` command output."""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

# Default route patterns
# ip route:  "default via X.X.X.X dev ethX"
_DEFAULT_ROUTE_IP = re.compile(
    r"^default\s+via\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", re.MULTILINE
)
# netstat -rn / clish: "0.0.0.0  0.0.0.0  X.X.X.X ..."
_DEFAULT_ROUTE_NETSTAT = re.compile(
    r"^0\.0\.0\.0\s+0\.0\.0\.0\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", re.MULTILINE
)
# clish show route: "S*    0.0.0.0/0 [1/0] via X.X.X.X"
_DEFAULT_ROUTE_CLISH = re.compile(
    r"0\.0\.0\.0/0.*?via\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})", re.IGNORECASE
)

# Any route line containing a given IP (used for peer route check)
_ROUTE_IP = re.compile(r"\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b")


@register_command_family(
    family="inspect_route_state",
    patterns=[
        r"ip\s+route",
        r"clish.*show route",
        r"netstat\s+-rn",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="safe_read_only",
    description="Inspect routing table for default route and peer reachability",
)
class RouteTableParser(BaseParser):
    name = "route_table"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        return (
            "ip route" in cmd_lower
            or "show route" in cmd_lower
            or "netstat -rn" in cmd_lower
        )

    def parse(
        self,
        command: str,
        output: str,
        version: str = "unknown",
        peer_ip: str | None = None,
    ) -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # --- Default route ---
        default_gw: str | None = None

        for pattern in (_DEFAULT_ROUTE_IP, _DEFAULT_ROUTE_NETSTAT, _DEFAULT_ROUTE_CLISH):
            m = pattern.search(output)
            if m:
                default_gw = m.group(1)
                break

        default_present = default_gw is not None
        signals.append(
            ExtractedSignal(
                signal_name="route.default_route_present",
                signal_value=str(default_present).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )

        if default_gw:
            signals.append(
                ExtractedSignal(
                    signal_name="route.default_gateway",
                    signal_value=default_gw,
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )

        # --- Peer route (only if peer_ip context is available) ---
        if peer_ip:
            # Check if any route line covers the peer IP
            # Simple heuristic: peer IP appears in the routing table output
            all_ips_in_routes = set(_ROUTE_IP.findall(output))
            peer_route_present = peer_ip in all_ips_in_routes

            signals.append(
                ExtractedSignal(
                    signal_name="route.peer_route_present",
                    signal_value=str(peer_route_present).lower(),
                    value_type="boolean",
                    confidence="medium",
                    extractor=self.name,
                )
            )
            if peer_route_present:
                notes.append(f"Peer IP {peer_ip} found in routing table")
            else:
                notes.append(
                    f"Peer IP {peer_ip} not explicitly found in routing table "
                    "(may be covered by default route)"
                )
        else:
            notes.append("peer_ip context not provided; skipping peer route check")

        status = "parsed" if signals else "unparsed"

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
