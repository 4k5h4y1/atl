"""Parser for `cpstat os` and `cpview` command output."""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

# CPU table pattern: header followed by rows of per-core data
# Example:
#   CPU    User(%)  System(%)  Idle(%)  Usage(%)
#     0       12        8        80       20
_CPU_HEADER = re.compile(r"CPU\s+User\(%\)\s+System\(%\)\s+Idle\(%\)\s+Usage\(%\)", re.IGNORECASE)
_CPU_ROW = re.compile(r"^\s*\d+\s+\d+\s+\d+\s+\d+\s+(\d+)", re.MULTILINE)

# Memory pattern from cpstat os
_MEM_PATTERN = re.compile(
    r"Memory\s+Total[:\s]+(\d+).*?Used[:\s]+(\d+)", re.IGNORECASE | re.DOTALL
)
# Alternative: "free -m" output: "Mem:  total  used  free ..."
_FREE_MEM_PATTERN = re.compile(
    r"Mem:\s+(\d+)\s+(\d+)\s+(\d+)", re.IGNORECASE
)

_CPU_HIGH_THRESHOLD = 85  # percent


@register_command_family(
    family="inspect_system_resources",
    patterns=[
        r"cpstat\s+os",
        r"cpview",
        r"top\s+",
        r"free\s+-m",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway", "management"],
    safety_class="safe_read_only",
    description="Inspect system CPU and memory resource utilization",
)
class CpviewParser(BaseParser):
    name = "cpview"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        return any(
            kw in cmd_lower for kw in ("cpstat os", "cpview", "free -m", "top ")
        )

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # --- CPU usage extraction ---
        cpu_usages: list[int] = [int(m) for m in _CPU_ROW.findall(output)]

        if cpu_usages:
            avg_cpu = sum(cpu_usages) // len(cpu_usages)
            cpu_high = any(u > _CPU_HIGH_THRESHOLD for u in cpu_usages)

            signals.append(
                ExtractedSignal(
                    signal_name="system.cpu_usage_pct",
                    signal_value=str(avg_cpu),
                    value_type="numeric",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="system.cpu_high",
                    signal_value=str(cpu_high).lower(),
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )
            if cpu_high:
                notes.append(
                    f"CPU high: core(s) exceeding {_CPU_HIGH_THRESHOLD}% threshold. "
                    f"Values: {cpu_usages}"
                )
        else:
            notes.append("No CPU usage rows found in output")

        # --- Memory extraction ---
        mem_high: bool | None = None

        mem_match = _MEM_PATTERN.search(output)
        if mem_match:
            total_mem = int(mem_match.group(1))
            used_mem = int(mem_match.group(2))
            if total_mem > 0:
                mem_pct = (used_mem * 100) // total_mem
                mem_high = mem_pct > 85
        else:
            free_match = _FREE_MEM_PATTERN.search(output)
            if free_match:
                total_mem = int(free_match.group(1))
                used_mem = int(free_match.group(2))
                if total_mem > 0:
                    mem_pct = (used_mem * 100) // total_mem
                    mem_high = mem_pct > 85

        if mem_high is not None:
            signals.append(
                ExtractedSignal(
                    signal_name="system.memory_high",
                    signal_value=str(mem_high).lower(),
                    value_type="boolean",
                    confidence="medium",
                    extractor=self.name,
                )
            )
            if mem_high:
                notes.append("Memory utilization above 85%")
        else:
            notes.append("No memory data found in output")

        status = "parsed" if signals else "unparsed"

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
