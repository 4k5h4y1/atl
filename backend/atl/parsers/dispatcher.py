"""Parser dispatcher — orchestrates parsing by selecting the right parser."""

import structlog

from atl.parsers.base import BaseParser, ExtractedSignal, ParseResult
from atl.parsers.generic_log import GenericLogParser
from atl.parsers.registry import ParserRegistry

try:
    from atl.log_analysis.log_detector import detect_log_type
    from atl.log_analysis.iked_parser import IkedParser
    _LOG_ANALYSIS_AVAILABLE = True
except ImportError:
    _LOG_ANALYSIS_AVAILABLE = False

logger = structlog.get_logger()

# Hard cap on input size to prevent regex backtracking on huge pastes.
# Inputs larger than this are truncated before parsing (note is added).
_MAX_OUTPUT_BYTES = 512_000  # 512 KB


class ParserDispatcher:
    """Dispatches command output to the appropriate parser.

    Selection order:
    1. Identify command family via ParserRegistry regex matching
    2. If family found, use that family's dedicated parser
    3. If no family match, try each registered parser's can_parse()
    4. If still nothing matches, fall back to GenericLogParser
    5. Never raises — always returns a ParseResult
    """

    def __init__(self) -> None:
        self._fallback = GenericLogParser()

    def dispatch(self, command: str, output: str, version: str = "unknown") -> ParseResult:
        """Dispatch command output to the best available parser."""
        # Coerce None to empty string (edge case: callers may pass None)
        command = command or ""
        output = output or ""

        # Truncate excessively large inputs to prevent regex catastrophic backtracking
        truncated_input = False
        original_size = len(output)
        if original_size > _MAX_OUTPUT_BYTES:
            output = output[:_MAX_OUTPUT_BYTES]
            truncated_input = True
            logger.warning(
                "parser_dispatcher_input_truncated",
                command=command[:80],
                original_size_bytes=original_size,
                cap_bytes=_MAX_OUTPUT_BYTES,
            )

        try:
            result = self._dispatch_inner(command, output, version)
            if truncated_input:
                result.notes.append(
                    f"Input truncated to {_MAX_OUTPUT_BYTES // 1024} KB before parsing — "
                    "output may be incomplete"
                )
            return result
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "parser_dispatcher_error",
                command=command[:80],
                error=str(exc),
            )
            # Always return something useful
            result = self._fallback.parse(command, output, version)
            result.notes.append(f"Dispatcher error: {exc!s}; fell back to generic_log")
            return result

    def _dispatch_inner(self, command: str, output: str, version: str) -> ParseResult:
        # Step 1: registry-based family identification
        family = ParserRegistry.identify_family(command)
        if family:
            parser = ParserRegistry.get_parser(family)
            if parser is not None:
                logger.debug(
                    "parser_dispatched_by_registry",
                    family=family,
                    parser=parser.name,
                    command=command[:80],
                )
                result = parser.parse(command, output, version)
                return result
            logger.warning("family_found_but_no_parser", family=family)

        # Step 2: can_parse() scan across all registered parsers
        for info in ParserRegistry.all_families():
            try:
                candidate: BaseParser = info.parser_class()
                if candidate.can_parse(command, output):
                    logger.debug(
                        "parser_dispatched_by_can_parse",
                        family=info.family,
                        parser=candidate.name,
                        command=command[:80],
                    )
                    return candidate.parse(command, output, version)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "parser_can_parse_error",
                    family=info.family,
                    error=str(exc),
                )

        # Step 2.5: Raw log file routing
        if _LOG_ANALYSIS_AVAILABLE and (
            command.strip() == "raw_log_input"
            or command.strip().startswith("raw_log")
        ):
            detected_type = detect_log_type(output)
            logger.info(
                "parser_dispatcher_raw_log_detected",
                detected_type=detected_type,
                output_length=len(output),
            )
            if detected_type == "iked_elg":
                return self._parse_raw_iked_log(output)

        # Step 3: generic fallback
        logger.debug("parser_fallback_to_generic", command=command[:80])
        return self._fallback.parse(command, output, version)

    def _parse_raw_iked_log(self, output: str) -> ParseResult:
        """Parse a raw iked.elg log file using IkedParser and convert to ParseResult."""
        try:
            parser = IkedParser()
            summary = parser.parse(output)

            extracted_signals = []
            for sig_dict in summary.signals:
                extracted_signals.append(
                    ExtractedSignal(
                        signal_name=sig_dict["signal_name"],
                        signal_value=sig_dict["signal_value"],
                        value_type=sig_dict.get("value_type", "string"),
                        confidence=sig_dict.get("confidence", "medium"),
                        extractor=sig_dict.get("extractor", "iked_parser"),
                    )
                )

            notes = [f"Raw iked.elg log: {issue}" for issue in summary.detected_issues]
            if not notes:
                notes = [f"Raw iked.elg log: {summary.total_lines} lines parsed, {len(summary.peers)} peer(s) found"]

            status = "parsed" if extracted_signals else "partial"

            logger.info(
                "parser_dispatcher_raw_iked_complete",
                signals_count=len(extracted_signals),
                peers_count=len(summary.peers),
                issues_count=len(summary.detected_issues),
            )

            return ParseResult(
                signals=extracted_signals,
                status=status,
                parser_name="iked_log_file",
                parser_version="1.0",
                notes=notes,
            )

        except Exception as exc:
            logger.warning("parser_dispatcher_raw_iked_failed", error=str(exc))
            return self._fallback.parse("raw_log_input", output, "unknown")
