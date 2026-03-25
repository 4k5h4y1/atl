"""Parser for `fw tab -t IKE_SA_table` command output."""

import re

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family


@register_command_family(
    family="inspect_phase1_state",
    patterns=[
        r"fw\s+tab\s+-t\s+IKE_SA_table",
        r"fw\s+tab\s+.*IKE_SA_table",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="safe_read_only",
    description="Inspect IKE Phase 1 SA table state",
)
class IkeSaTableParser(BaseParser):
    name = "ike_sa_table"
    version = "1.0"

    # Pattern matches lines like:
    #   localhost  IKE_SA_table  8171  0  2  0
    #   <host>     <table_name>  <id>  <#VALS>  <#PEAK>  <#SLINKS>
    _VALS_PATTERN = re.compile(r"IKE_SA_table\s+\d+\s+(\d+)")

    def can_parse(self, command: str, output: str) -> bool:
        return "IKE_SA_table" in command

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        matches = self._VALS_PATTERN.findall(output)

        if matches:
            total_vals = sum(int(m) for m in matches)
            signals.append(
                ExtractedSignal(
                    signal_name="ike.phase1_sa_count",
                    signal_value=str(total_vals),
                    value_type="numeric",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="ike.phase1_sa_present",
                    signal_value=str(total_vals > 0).lower(),
                    value_type="boolean",
                    confidence="high",
                    extractor=self.name,
                )
            )
            status = "parsed"
        else:
            # Table present in output but couldn't parse the value rows
            if "IKE_SA_table" in output:
                status = "partial"
                notes.append("IKE_SA_table header found but no value rows matched")
            else:
                status = "unparsed"
                notes.append("IKE_SA_table not found in output")

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
