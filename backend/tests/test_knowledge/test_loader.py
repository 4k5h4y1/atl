"""Tests for the structured knowledge YAML loader."""

import pytest
from pathlib import Path
from atl.knowledge.structured.loader import KnowledgeLoader, TroubleshootingEntry


ENTRIES_DIR = Path(__file__).parent.parent.parent / "atl" / "knowledge" / "structured" / "entries"

EXPECTED_ENTRY_IDS = {
    "ikev1_phase1_proposal_mismatch",
    "ikev1_phase1_key_exchange_failure",
    "ikev1_phase1_psk_mismatch",
    "ikev1_phase1_cert_auth_failure",
    "ikev1_phase2_proposal_mismatch",
    "ikev1_phase2_pfs_mismatch",
    "ikev1_phase2_enc_domain_mismatch",
    "ikev2_init_proposal_mismatch",
    "ikev2_auth_failure",
    "ikev2_enc_domain_mismatch",
    "traffic_not_matching_vpn",
    "traffic_enc_domain_overlap",
    "traffic_implicit_rule_mismatch",
    "traffic_rulebase_block",
    "traffic_wrong_tunnel",
    "traffic_drop_in_kernel",
    "intermittent_tunnel_drop",
    "intermittent_traffic_failure",
}


class TestKnowledgeLoader:
    """Tests for KnowledgeLoader."""

    @pytest.fixture
    def loader(self):
        return KnowledgeLoader()

    @pytest.fixture
    def all_entries(self, loader):
        return loader.load_all()

    def test_all_18_entries_load_without_error(self, all_entries):
        """All 18 YAML files must load without raising exceptions."""
        assert len(all_entries) == 18, (
            f"Expected 18 entries, got {len(all_entries)}. "
            f"IDs loaded: {[e.id for e in all_entries]}"
        )

    def test_all_expected_entry_ids_present(self, all_entries):
        """Each expected entry ID must be present in the loaded entries."""
        loaded_ids = {e.id for e in all_entries}
        missing = EXPECTED_ENTRY_IDS - loaded_ids
        extra = loaded_ids - EXPECTED_ENTRY_IDS
        assert not missing, f"Missing entries: {missing}"
        assert not extra, f"Unexpected entries: {extra}"

    def test_entries_are_troubleshooting_entry_instances(self, all_entries):
        """All loaded entries must be TroubleshootingEntry instances."""
        for entry in all_entries:
            assert isinstance(entry, TroubleshootingEntry), (
                f"Entry '{entry.id}' is {type(entry)}, expected TroubleshootingEntry"
            )

    def test_required_fields_present_on_all_entries(self, all_entries):
        """Each entry must have all required fields populated."""
        required_str_fields = ["id", "title", "issue_mode", "issue_class", "decision_tree_position"]
        required_list_fields = ["applies_to_versions", "applies_to_deployment_modes", "preconditions"]

        for entry in all_entries:
            for f in required_str_fields:
                val = getattr(entry, f)
                assert val, f"Entry '{entry.id}' has empty required field '{f}'"
            for f in required_list_fields:
                val = getattr(entry, f)
                assert isinstance(val, list), (
                    f"Entry '{entry.id}' field '{f}' is not a list: {type(val)}"
                )

    def test_issue_mode_values_are_valid(self, all_entries):
        """issue_mode must be one of the three valid values."""
        valid_modes = {"tunnel_down", "traffic_failure", "intermittent"}
        for entry in all_entries:
            assert entry.issue_mode in valid_modes, (
                f"Entry '{entry.id}' has invalid issue_mode '{entry.issue_mode}'"
            )

    def test_issue_mode_counts(self, all_entries):
        """Verify expected counts per issue_mode."""
        by_mode: dict[str, list[str]] = {"tunnel_down": [], "traffic_failure": [], "intermittent": []}
        for entry in all_entries:
            by_mode[entry.issue_mode].append(entry.id)

        assert len(by_mode["tunnel_down"]) == 10, (
            f"Expected 10 tunnel_down entries, got {len(by_mode['tunnel_down'])}: {by_mode['tunnel_down']}"
        )
        assert len(by_mode["traffic_failure"]) == 6, (
            f"Expected 6 traffic_failure entries, got {len(by_mode['traffic_failure'])}: {by_mode['traffic_failure']}"
        )
        assert len(by_mode["intermittent"]) == 2, (
            f"Expected 2 intermittent entries, got {len(by_mode['intermittent'])}: {by_mode['intermittent']}"
        )

    def test_supporting_signals_are_dicts_with_required_keys(self, all_entries):
        """Each supporting_signal must have signal_name, strength, and description."""
        for entry in all_entries:
            for sig in entry.supporting_signals:
                assert "signal_name" in sig, (
                    f"Entry '{entry.id}' supporting signal missing 'signal_name': {sig}"
                )
                assert "strength" in sig, (
                    f"Entry '{entry.id}' supporting signal missing 'strength': {sig}"
                )
                assert sig["strength"] in ("strong", "moderate", "weak"), (
                    f"Entry '{entry.id}' supporting signal has invalid strength '{sig['strength']}'"
                )

    def test_contradicting_signals_are_dicts_with_required_keys(self, all_entries):
        """Each contradicting_signal must have signal_name and strength."""
        for entry in all_entries:
            for sig in entry.contradicting_signals:
                assert "signal_name" in sig, (
                    f"Entry '{entry.id}' contradicting signal missing 'signal_name': {sig}"
                )
                assert "strength" in sig, (
                    f"Entry '{entry.id}' contradicting signal missing 'strength': {sig}"
                )

    def test_missing_evidence_targets_structure(self, all_entries):
        """Each missing_evidence_target must have required keys."""
        for entry in all_entries:
            for target in entry.missing_evidence_targets:
                assert "evidence_name" in target, (
                    f"Entry '{entry.id}' missing_evidence_target missing 'evidence_name': {target}"
                )
                assert "command_family" in target, (
                    f"Entry '{entry.id}' missing_evidence_target missing 'command_family': {target}"
                )
                assert "priority" in target, (
                    f"Entry '{entry.id}' missing_evidence_target missing 'priority': {target}"
                )
                assert target["priority"] in ("high", "medium", "low"), (
                    f"Entry '{entry.id}' missing_evidence_target has invalid priority '{target['priority']}'"
                )

    def test_ike_version_values_are_valid_or_null(self, all_entries):
        """applies_to_ike_version must be ikev1, ikev2, both, or None."""
        valid_ike = {"ikev1", "ikev2", "both", None}
        for entry in all_entries:
            assert entry.applies_to_ike_version in valid_ike, (
                f"Entry '{entry.id}' has invalid applies_to_ike_version "
                f"'{entry.applies_to_ike_version}'"
            )

    def test_ikev1_entries_have_correct_ike_version(self, all_entries):
        """Entries with 'ikev1' in their ID should have applies_to_ike_version == 'ikev1'."""
        ikev1_ids = [e.id for e in all_entries if e.id.startswith("ikev1_")]
        for entry in all_entries:
            if entry.id in ikev1_ids:
                assert entry.applies_to_ike_version == "ikev1", (
                    f"Entry '{entry.id}' expected ike_version=ikev1, got '{entry.applies_to_ike_version}'"
                )

    def test_ikev2_entries_have_correct_ike_version(self, all_entries):
        """Entries with 'ikev2' in their ID should have applies_to_ike_version == 'ikev2'."""
        for entry in all_entries:
            if entry.id.startswith("ikev2_"):
                assert entry.applies_to_ike_version == "ikev2", (
                    f"Entry '{entry.id}' expected ike_version=ikev2, got '{entry.applies_to_ike_version}'"
                )

    def test_traffic_entries_have_null_ike_version(self, all_entries):
        """Traffic entries should have applies_to_ike_version == None."""
        for entry in all_entries:
            if entry.id.startswith("traffic_"):
                assert entry.applies_to_ike_version is None, (
                    f"Entry '{entry.id}' expected ike_version=None, got '{entry.applies_to_ike_version}'"
                )

    def test_entries_have_at_least_one_recommended_command_family(self, all_entries):
        """Every entry should recommend at least one command family."""
        for entry in all_entries:
            assert len(entry.recommended_command_families) >= 1, (
                f"Entry '{entry.id}' has no recommended_command_families"
            )

    def test_load_single_entry_by_id(self, loader):
        """Test loading the proposal_mismatch entry directly."""
        entries_dir = loader.ENTRIES_DIR
        path = entries_dir / "ikev1_phase1_proposal_mismatch.yaml"
        entry = loader._load_file(path)
        assert entry.id == "ikev1_phase1_proposal_mismatch"
        assert entry.title == "IKEv1 Phase 1 Proposal Mismatch"
        assert entry.issue_mode == "tunnel_down"
        assert entry.issue_class == "tunnel_down.ikev1.phase1.proposal_mismatch"
        assert "R81.10" in entry.applies_to_versions

    def test_missing_required_field_raises_value_error(self, loader):
        """Loader must raise ValueError when a required field is missing."""
        incomplete_data = {
            "title": "Test Entry",
            "issue_mode": "tunnel_down",
            "issue_class": "test.class",
            # Missing 'id' and other required fields
        }
        with pytest.raises(ValueError, match="Missing required field"):
            loader._validate_and_build(incomplete_data, "test_source")

    def test_invalid_issue_mode_raises_value_error(self, loader):
        """Loader must raise ValueError when issue_mode is invalid."""
        bad_data = {
            "id": "test_entry",
            "title": "Test",
            "issue_mode": "invalid_mode",
            "issue_class": "test.class",
            "applies_to_versions": ["R81"],
            "applies_to_deployment_modes": ["standalone"],
            "decision_tree_position": "§3.1",
            "preconditions": [],
        }
        with pytest.raises(ValueError, match="Invalid issue_mode"):
            loader._validate_and_build(bad_data, "test_source")
