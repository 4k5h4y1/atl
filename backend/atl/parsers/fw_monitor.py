"""Parser for `fw monitor` command output."""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

# fw monitor lines typically look like:
#   [i]: <packet details>   — inbound pre-inspect
#   [I]: <packet details>   — inbound post-inspect
#   [o]: <packet details>   — outbound pre-inspect
#   [O]: <packet details>   — outbound post-inspect
#   [e]: <packet details>   — encrypt (VPN outbound pre)
#   [E]: <packet details>   — encrypt (VPN outbound post)
# Phases indicating VPN path: "Oe" or "OE" appear together
_PHASE_MARKER = re.compile(r"\[([iIoOeE])\]")

# VPN encrypt phases
_VPN_PHASES = {"e", "E"}
# Egress phases
_EGRESS_PHASES = {"o", "O"}


@register_command_family(
    family="collect_fw_monitor",
    patterns=[
        r"fw\s+monitor",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="transient_debug_caution",
    description="Collect fw monitor packet capture and extract traffic path signals",
)
class FwMonitorParser(BaseParser):
    name = "fw_monitor"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        return "fw monitor" in command.lower()

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # Collect all phases seen in the output
        phases_seen: set[str] = set(_PHASE_MARKER.findall(output))

        reaches_vpn = bool(phases_seen & _VPN_PHASES)
        reaches_egress = bool(phases_seen & _EGRESS_PHASES)

        # Last fw monitor phase in order of significance
        # Priority: E > e > O > o > I > i
        phase_priority = ["E", "e", "O", "o", "I", "i"]
        last_phase = ""
        for p in phase_priority:
            if p in phases_seen:
                last_phase = p
                break

        if phases_seen:
            signals.append(
                ExtractedSignal(
                    signal_name="traffic.fw_monitor_phase_reached",
                    signal_value=last_phase or ",".join(sorted(phases_seen)),
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )

        signals.append(
            ExtractedSignal(
                signal_name="traffic.reaches_vpn_path",
                signal_value=str(reaches_vpn).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )
        signals.append(
            ExtractedSignal(
                signal_name="traffic.reaches_egress",
                signal_value=str(reaches_egress).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )

        if phases_seen:
            notes.append(f"fw monitor phases observed: {sorted(phases_seen)}")
        else:
            notes.append("No fw monitor phase markers [i/I/o/O/e/E] found in output")

        status = "parsed" if phases_seen else ("partial" if output.strip() else "unparsed")

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
