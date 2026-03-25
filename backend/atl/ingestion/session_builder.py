"""Orchestrates the full ingestion pipeline for ATL."""

from dataclasses import dataclass
from typing import Optional


@dataclass
class BuiltSession:
    """Result of building a session from a transcript."""

    product_version: str
    deployment_mode: str
    scenario_type: str
    peer_ip: Optional[str]
    ike_version: Optional[str]
    turns: list           # list of RawTurn objects
    metadata: object      # ExtractedMetadata
    cleaning_audit: object  # CleaningResult
    issue_mode: Optional[str] = None  # "tunnel_down", "traffic_failure", "intermittent", or None


class SessionBuilder:
    """Orchestrates the full ingestion pipeline."""

    def __init__(self) -> None:
        from atl.ingestion.cleaner import TranscriptCleaner
        from atl.ingestion.metadata_extractor import MetadataExtractor
        from atl.ingestion.segmenter import TranscriptSegmenter

        self.cleaner = TranscriptCleaner()
        self.segmenter = TranscriptSegmenter()
        self.extractor = MetadataExtractor()

    def build(self, raw_transcript: str) -> BuiltSession:
        """Full pipeline: clean → segment → extract metadata → return BuiltSession."""
        from atl.ingestion.segmenter import RawTurn

        # Step 1: Clean
        cleaning_result = self.cleaner.clean(raw_transcript)

        # Step 2: Segment into turns
        turns = self.segmenter.segment(cleaning_result.cleaned_text)

        # Fallback: if no prompt patterns matched (e.g. raw IKE/VPN debug log),
        # treat the entire cleaned text as one synthetic turn so the rest of the
        # pipeline has something to work with.
        if not turns and cleaning_result.cleaned_text.strip():
            turns = [
                RawTurn(
                    sequence_number=1,
                    device_role="unknown",
                    host_identifier=None,
                    raw_command="raw_log_input",
                    raw_output=cleaning_result.cleaned_text.strip(),
                    prompt_matched="fallback_no_prompt",
                )
            ]

        # Step 3: Extract metadata
        metadata = self.extractor.extract(turns, cleaning_result.cleaned_text)

        # Resolve top-level scalar fields — fall back to sensible defaults
        product_version = metadata.product_version or 'unknown'
        deployment_mode = metadata.deployment_mode or 'standalone'

        # Infer scenario_type from IKE presence (can be extended later)
        if metadata.ike_version or metadata.peer_ip:
            scenario_type = 'site_to_site'
        else:
            scenario_type = 'site_to_site'  # default; Phase 3 will refine this

        return BuiltSession(
            product_version=product_version,
            deployment_mode=deployment_mode,
            scenario_type=scenario_type,
            peer_ip=metadata.peer_ip,
            ike_version=metadata.ike_version,
            turns=turns,
            metadata=metadata,
            cleaning_audit=cleaning_result,
            issue_mode=metadata.issue_mode,
        )
