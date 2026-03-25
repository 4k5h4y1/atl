"""Parser for `fw ctl zdebug + drop` command output."""

import re
from collections import Counter

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.registry import register_command_family

# Drop reason: "drop reason: <reason text>"
_DROP_REASON = re.compile(r"drop reason[:\s]+(.+?)(?:\s*;|\s*$)", re.IGNORECASE | re.MULTILINE)
# fw_log_drop entries: contain connection / drop info
_FW_LOG_DROP = re.compile(r"fw_log_drop", re.IGNORECASE)


@register_command_family(
    family="collect_zdebug_drop",
    patterns=[
        r"fw\s+ctl\s+zdebug.*drop",
        r"zdebug.*\+.*drop",
    ],
    version_range=("R80.10", "R82.10"),
    device_roles=["gateway"],
    safety_class="transient_debug_caution",
    description="Collect fw ctl zdebug drop events and extract drop reason signals",
)
class ZdebugDropParser(BaseParser):
    name = "zdebug_drop"
    version = "1.0"

    def can_parse(self, command: str, output: str) -> bool:
        cmd_lower = command.lower()
        return "zdebug" in cmd_lower and "drop" in cmd_lower

    def parse(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        signals: list[ExtractedSignal] = []
        notes: list[str] = []

        # Count fw_log_drop entries as proxy for drop event count
        fw_drop_hits = _FW_LOG_DROP.findall(output)

        # Extract all drop reason strings
        reason_matches = _DROP_REASON.findall(output)
        cleaned_reasons = [r.strip() for r in reason_matches if r.strip()]

        drop_detected = bool(fw_drop_hits) or bool(cleaned_reasons)
        drop_count = max(len(fw_drop_hits), len(cleaned_reasons))

        signals.append(
            ExtractedSignal(
                signal_name="traffic.drop_detected",
                signal_value=str(drop_detected).lower(),
                value_type="boolean",
                confidence="high",
                extractor=self.name,
            )
        )
        signals.append(
            ExtractedSignal(
                signal_name="traffic.drop_count",
                signal_value=str(drop_count),
                value_type="numeric",
                confidence="medium",
                extractor=self.name,
            )
        )

        if cleaned_reasons:
            reason_counter: Counter[str] = Counter(cleaned_reasons)
            most_common_reason = reason_counter.most_common(1)[0][0]
            unique_reasons = list(dict.fromkeys(cleaned_reasons))  # deduplicate, preserve order

            signals.append(
                ExtractedSignal(
                    signal_name="traffic.drop_reason",
                    signal_value=most_common_reason,
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )
            signals.append(
                ExtractedSignal(
                    signal_name="traffic.drop_reasons_all",
                    signal_value=", ".join(unique_reasons),
                    value_type="string",
                    confidence="high",
                    extractor=self.name,
                )
            )
            notes.append(f"Found {len(cleaned_reasons)} drop reason entries, {len(unique_reasons)} unique")
        else:
            notes.append("No 'drop reason' lines found in zdebug output")

        if drop_detected:
            notes.append(f"Drop events detected: {drop_count}")

        status = "parsed" if drop_detected else ("partial" if output.strip() else "unparsed")

        return ParseResult(
            signals=signals,
            status=status,
            parser_name=self.name,
            parser_version=self.version,
            notes=notes,
        )
