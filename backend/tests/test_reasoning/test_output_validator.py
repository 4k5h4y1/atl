"""Tests for OutputValidator — schema and policy enforcement."""

import pytest

import atl.commands.families  # noqa: F401 — triggers _register_all() on import
from atl.reasoning.output_validator import OutputValidator, ValidationError
from atl.state.session_state import SessionState, SessionStateManager


@pytest.fixture(autouse=True)
def clear_session_state():
    SessionStateManager.clear_all()
    yield
    SessionStateManager.clear_all()


@pytest.fixture
def validator() -> OutputValidator:
    return OutputValidator()


@pytest.fixture
def session_state() -> SessionState:
    return SessionStateManager.get_or_create("validator-test-session")


def make_valid_output(
    command_family: str = "inspect_phase1_state",
    safety_class: str = "safe_read_only",
) -> dict:
    """Return a minimal output dict that satisfies all schema requirements."""
    return {
        "after_turn": 1,
        "environment": {
            "version": "R81.10",
            "deployment_mode": "standalone",
            "environment_confidence": "high",
        },
        "triage_context": {
            "peer_ip": "10.0.0.1",
            "issue_mode": "tunnel_down",
            "ike_version": "ikev1",
            "was_working_before": True,
            "change_type": None,
        },
        "hypotheses": [
            {
                "id": "ikev1_phase1_proposal_mismatch",
                "rank": 1,
                "label": "IKEv1 Phase 1 Proposal Mismatch",
                "confidence_band": "high",
                "supporting_evidence": [],
                "contradicting_evidence": [],
                "missing_evidence": [],
                "rationale": "Strong signals present.",
            }
        ],
        "recommended_next_step": {
            "command_family": command_family,
            "rendered_command": "fw tab -t IKE_SA_table -s",
            "safety_class": safety_class,
            "why_now": "Verify Phase 1 SA exists.",
            "expected_discriminator": "Confirms or rules out Phase 1 failure.",
            "caution_notes": [],
        },
        "citations": ["ikev1_phase1_proposal_mismatch"],
        "decision_tree_position": "§3.1.1",
        "reasoning_trace": "Deterministic pre-rank completed.",
    }


class TestOutputValidatorSchemaCheck:
    """Schema completeness validation."""

    def test_valid_output_passes(self, validator: OutputValidator, session_state: SessionState):
        """A complete, correct output should pass validation."""
        output = make_valid_output()
        is_valid, errors, cleaned = validator.validate(output, session_state, [])
        assert is_valid, f"Expected valid, got errors: {errors}"
        assert errors == []

    def test_missing_after_turn_fails(self, validator: OutputValidator, session_state: SessionState):
        """Missing 'after_turn' field must cause validation failure."""
        output = make_valid_output()
        del output["after_turn"]
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert not is_valid
        assert any(e.field == "after_turn" for e in errors)

    def test_missing_hypotheses_fails(self, validator: OutputValidator, session_state: SessionState):
        """Missing 'hypotheses' field must cause validation failure."""
        output = make_valid_output()
        del output["hypotheses"]
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert not is_valid
        assert any(e.field == "hypotheses" for e in errors)

    def test_missing_recommended_next_step_fails(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """Missing 'recommended_next_step' field must cause validation failure."""
        output = make_valid_output()
        del output["recommended_next_step"]
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert not is_valid
        assert any(e.field == "recommended_next_step" for e in errors)

    def test_missing_citations_fails(self, validator: OutputValidator, session_state: SessionState):
        """Missing 'citations' field must cause validation failure."""
        output = make_valid_output()
        del output["citations"]
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert not is_valid

    def test_null_recommended_next_step_is_valid(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """recommended_next_step=null (None) is explicitly permitted."""
        output = make_valid_output()
        output["recommended_next_step"] = None
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert is_valid, f"Expected valid with null next_step, got errors: {errors}"

    def test_multiple_missing_fields_reported(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """All missing fields should be reported, not just the first one."""
        output = make_valid_output()
        del output["after_turn"]
        del output["citations"]
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert not is_valid
        assert len(errors) >= 2

    def test_validation_error_repr(self):
        """ValidationError repr should be readable."""
        err = ValidationError("field.name", "something went wrong")
        assert "field.name" in repr(err)
        assert "something went wrong" in repr(err)


class TestOutputValidatorCommandFamily:
    """Command family policy validation."""

    def test_unknown_command_family_rejected(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """An unregistered command family must be rejected."""
        output = make_valid_output(command_family="nonexistent_family_xyz")
        is_valid, errors, cleaned = validator.validate(output, session_state, [])
        # Validation should fail or the next_step should be nulled out
        family_errors = [
            e for e in errors
            if "command_family" in e.field and "Unknown" in e.message
        ]
        assert family_errors or cleaned.get("recommended_next_step") is None, (
            "Unknown family should either produce an error or null out the next step"
        )

    def test_known_command_family_passes(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """A known, registered command family should pass validation."""
        output = make_valid_output(
            command_family="inspect_phase1_state",
            safety_class="safe_read_only",
        )
        is_valid, errors, _ = validator.validate(output, session_state, [])
        assert is_valid, f"Expected valid for known family, got errors: {errors}"

    def test_wrong_safety_class_is_corrected(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """If LLM provides the wrong safety_class, it should be corrected in-place."""
        output = make_valid_output(
            command_family="inspect_phase1_state",
            safety_class="transient_debug_caution",  # wrong — should be safe_read_only
        )
        is_valid, errors, cleaned = validator.validate(output, session_state, [])
        assert is_valid, f"Wrong safety class should be auto-corrected, got errors: {errors}"
        assert cleaned["recommended_next_step"]["safety_class"] == "safe_read_only"


class TestOutputValidatorBlockedCommands:
    """Blocked config-change commands must be rejected."""

    def test_blocked_config_change_family_rejected(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """
        A command family registered as blocked_config_change must be rejected
        and the recommended_next_step nulled out.
        """
        from atl.commands.registry import CommandFamily, CommandFamilyRegistry

        # Register a fake blocked family for this test
        blocked = CommandFamily(
            family="fake_blocked_family",
            description="Blocked test family",
            example_commands=["set interface eth0 ip 1.2.3.4"],
            safety_class="blocked_config_change",
            device_roles=["gateway"],
            version_range=("R80.10", "R82.10"),
        )
        CommandFamilyRegistry.register(blocked)

        output = make_valid_output(
            command_family="fake_blocked_family",
            safety_class="blocked_config_change",
        )
        is_valid, errors, cleaned = validator.validate(output, session_state, [])

        assert not is_valid or cleaned.get("recommended_next_step") is None, (
            "Blocked family must either fail validation or null out next_step"
        )
        blocked_errors = [e for e in errors if "blocked" in e.message.lower()]
        assert blocked_errors, f"Expected a 'blocked' error, got: {errors}"
        assert cleaned.get("recommended_next_step") is None


class TestOutputValidatorCautionNotes:
    """Caution notes are injected for transient_debug_caution commands."""

    def test_caution_notes_added_for_debug_command(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """If caution_notes is empty for a transient_debug command, a note must be injected."""
        output = make_valid_output(
            command_family="collect_ike_debug",
            safety_class="transient_debug_caution",
        )
        output["recommended_next_step"]["caution_notes"] = []

        is_valid, errors, cleaned = validator.validate(output, session_state, [])
        assert is_valid, f"Expected valid, got errors: {errors}"

        caution_notes = cleaned["recommended_next_step"]["caution_notes"]
        assert len(caution_notes) > 0, "A caution note must be injected for debug commands"

    def test_existing_caution_notes_preserved(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """If caution_notes already has content, it must not be overwritten."""
        output = make_valid_output(
            command_family="collect_ike_debug",
            safety_class="transient_debug_caution",
        )
        original_note = "Custom caution note from LLM."
        output["recommended_next_step"]["caution_notes"] = [original_note]

        is_valid, errors, cleaned = validator.validate(output, session_state, [])
        assert is_valid
        assert original_note in cleaned["recommended_next_step"]["caution_notes"]

    def test_safe_read_only_does_not_inject_caution(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """safe_read_only commands must not have caution notes injected."""
        output = make_valid_output(
            command_family="inspect_phase1_state",
            safety_class="safe_read_only",
        )
        output["recommended_next_step"]["caution_notes"] = []

        is_valid, errors, cleaned = validator.validate(output, session_state, [])
        assert is_valid
        # safe_read_only should leave caution_notes empty
        assert cleaned["recommended_next_step"]["caution_notes"] == []


class TestOutputValidatorRecentlyRecommended:
    """Recently recommended families are noted but not blocked."""

    def test_recently_recommended_still_passes(
        self, validator: OutputValidator, session_state: SessionState
    ):
        """A recently recommended family should not be blocked — just logged."""
        output = make_valid_output(command_family="inspect_phase1_state")
        is_valid, errors, _ = validator.validate(
            output, session_state, recently_recommended=["inspect_phase1_state"]
        )
        assert is_valid, (
            "Recently recommended family should still be valid — only logged, not blocked"
        )
