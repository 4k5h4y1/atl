"""Load and validate structured troubleshooting YAML entries."""

from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path
import yaml


@dataclass
class TroubleshootingEntry:
    id: str
    title: str
    issue_mode: str
    issue_class: str
    applies_to_versions: list[str]
    applies_to_deployment_modes: list[str]
    applies_to_ike_version: Optional[str]
    decision_tree_position: str
    preconditions: list[str]
    triage_questions: list[dict]
    supporting_signals: list[dict]
    contradicting_signals: list[dict]
    missing_evidence_targets: list[dict]
    recommended_command_families: list[str]
    expected_outputs: list[dict]
    interpretation_rules: list[str]
    safety_notes: list[str]
    source_references: list[str]
    confidence_guidance: str


class KnowledgeLoader:
    """Loads and validates structured troubleshooting YAML entries."""

    ENTRIES_DIR = Path(__file__).parent / "entries"

    def load_all(self) -> list[TroubleshootingEntry]:
        """Load all YAML entries from the entries directory."""
        entries = []
        for yaml_file in sorted(self.ENTRIES_DIR.glob("*.yaml")):
            if yaml_file.name.startswith("_"):
                continue  # skip schema and other meta files
            entry = self._load_file(yaml_file)
            if entry:
                entries.append(entry)
        return entries

    def _load_file(self, path: Path) -> Optional[TroubleshootingEntry]:
        """Load and validate a single YAML entry."""
        with open(path) as f:
            data = yaml.safe_load(f)
        return self._validate_and_build(data, str(path))

    def _validate_and_build(self, data: dict, source: str) -> TroubleshootingEntry:
        """Validate required fields and build TroubleshootingEntry."""
        required_fields = [
            "id",
            "title",
            "issue_mode",
            "issue_class",
            "applies_to_versions",
            "applies_to_deployment_modes",
            "decision_tree_position",
            "preconditions",
        ]
        for required_field in required_fields:
            if required_field not in data:
                raise ValueError(
                    f"Missing required field '{required_field}' in {source}"
                )

        valid_issue_modes = {"tunnel_down", "traffic_failure", "intermittent"}
        if data["issue_mode"] not in valid_issue_modes:
            raise ValueError(
                f"Invalid issue_mode '{data['issue_mode']}' in {source}. "
                f"Must be one of: {valid_issue_modes}"
            )

        return TroubleshootingEntry(
            id=data["id"],
            title=data["title"],
            issue_mode=data["issue_mode"],
            issue_class=data["issue_class"],
            applies_to_versions=data.get("applies_to_versions", []),
            applies_to_deployment_modes=data.get(
                "applies_to_deployment_modes", ["standalone", "distributed"]
            ),
            applies_to_ike_version=data.get("applies_to_ike_version"),
            decision_tree_position=data.get("decision_tree_position", ""),
            preconditions=data.get("preconditions", []),
            triage_questions=data.get("triage_questions", []),
            supporting_signals=data.get("supporting_signals", []),
            contradicting_signals=data.get("contradicting_signals", []),
            missing_evidence_targets=data.get("missing_evidence_targets", []),
            recommended_command_families=data.get("recommended_command_families", []),
            expected_outputs=data.get("expected_outputs", []),
            interpretation_rules=data.get("interpretation_rules", []),
            safety_notes=data.get("safety_notes", []),
            source_references=data.get("source_references", []),
            confidence_guidance=data.get("confidence_guidance", ""),
        )
