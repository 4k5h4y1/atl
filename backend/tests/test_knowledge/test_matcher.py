"""Tests for the EntryMatcher."""

import pytest
from atl.knowledge.structured.loader import KnowledgeLoader
from atl.knowledge.structured.matcher import EntryMatcher


@pytest.fixture
def matcher():
    return EntryMatcher()


@pytest.fixture
def all_entries():
    return KnowledgeLoader().load_all()


class TestEntryMatcherBasicFiltering:
    """Tests for basic context-level filtering."""

    def test_ikev1_entries_match_tunnel_down_ikev1_context(self, matcher):
        """IKEv1 entries must match when issue_mode=tunnel_down, ike_version=ikev1."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev1"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        expected_ikev1_ids = {
            "ikev1_phase1_proposal_mismatch",
            "ikev1_phase1_key_exchange_failure",
            "ikev1_phase1_psk_mismatch",
            "ikev1_phase1_cert_auth_failure",
            "ikev1_phase2_proposal_mismatch",
            "ikev1_phase2_pfs_mismatch",
            "ikev1_phase2_enc_domain_mismatch",
        }
        for expected_id in expected_ikev1_ids:
            assert expected_id in ids, (
                f"Expected '{expected_id}' in matches for tunnel_down/ikev1 context"
            )

    def test_ikev2_entries_do_not_match_when_ike_version_is_ikev1(self, matcher):
        """IKEv2-specific entries must NOT match when ike_version=ikev1."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev1"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        ikev2_only_ids = {
            "ikev2_init_proposal_mismatch",
            "ikev2_auth_failure",
            "ikev2_enc_domain_mismatch",
        }
        for ikev2_id in ikev2_only_ids:
            assert ikev2_id not in ids, (
                f"IKEv2 entry '{ikev2_id}' should NOT match for ike_version=ikev1"
            )

    def test_ikev1_entries_do_not_match_when_ike_version_is_ikev2(self, matcher):
        """IKEv1-specific entries must NOT match when ike_version=ikev2."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev2"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        ikev1_specific = {
            "ikev1_phase1_proposal_mismatch",
            "ikev1_phase1_key_exchange_failure",
            "ikev1_phase1_psk_mismatch",
            "ikev1_phase1_cert_auth_failure",
        }
        for ikev1_id in ikev1_specific:
            assert ikev1_id not in ids, (
                f"IKEv1 entry '{ikev1_id}' should NOT match for ike_version=ikev2"
            )

    def test_ikev2_entries_match_tunnel_down_ikev2_context(self, matcher):
        """IKEv2 entries must match when issue_mode=tunnel_down, ike_version=ikev2."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev2"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        expected_ikev2_ids = {
            "ikev2_init_proposal_mismatch",
            "ikev2_auth_failure",
            "ikev2_enc_domain_mismatch",
        }
        for expected_id in expected_ikev2_ids:
            assert expected_id in ids, (
                f"Expected '{expected_id}' in matches for tunnel_down/ikev2 context"
            )

    def test_traffic_entries_match_traffic_failure_issue_mode(self, matcher):
        """Traffic entries must match when issue_mode=traffic_failure."""
        ctx = {"issue_mode": "traffic_failure"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        expected_traffic_ids = {
            "traffic_not_matching_vpn",
            "traffic_enc_domain_overlap",
            "traffic_implicit_rule_mismatch",
            "traffic_rulebase_block",
            "traffic_wrong_tunnel",
            "traffic_drop_in_kernel",
        }
        for expected_id in expected_traffic_ids:
            assert expected_id in ids, (
                f"Expected '{expected_id}' in matches for traffic_failure context"
            )

    def test_ikev1_tunnel_down_entries_do_not_match_traffic_failure(self, matcher):
        """Tunnel-down entries must NOT match when issue_mode=traffic_failure."""
        ctx = {"issue_mode": "traffic_failure"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        tunnel_down_ids = {
            "ikev1_phase1_proposal_mismatch",
            "ikev1_phase2_proposal_mismatch",
            "ikev2_init_proposal_mismatch",
        }
        for td_id in tunnel_down_ids:
            assert td_id not in ids, (
                f"Tunnel-down entry '{td_id}' should NOT match for traffic_failure context"
            )

    def test_intermittent_entries_match_intermittent_issue_mode(self, matcher):
        """Intermittent entries must match when issue_mode=intermittent."""
        ctx = {"issue_mode": "intermittent"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        assert "intermittent_tunnel_drop" in ids
        assert "intermittent_traffic_failure" in ids

    def test_no_issue_mode_returns_all_entries(self, matcher):
        """With no issue_mode in context, all entries should match."""
        ctx: dict = {}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        assert len(results) == 18, (
            f"Expected 18 entries with no context filter, got {len(results)}"
        )

    def test_unknown_ike_version_matches_ikev1_entries(self, matcher):
        """ike_version=unknown should match ikev1 entries (precondition allows unknown).

        IKEv1 entries have precondition 'ike_version == ikev1 OR ike_version == unknown',
        so they explicitly match when ike_version is unknown.

        IKEv2 entries have precondition 'ike_version == ikev2' (no OR unknown), so they
        do NOT match when ike_version is unknown — this is intentional, since IKEv2 must
        be confirmed before ikev2 hypotheses are surfaced.
        """
        ctx = {"issue_mode": "tunnel_down", "ike_version": "unknown"}
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        # IKEv1 entries explicitly allow ike_version == unknown in their preconditions
        assert "ikev1_phase1_proposal_mismatch" in ids, (
            "ikev1 entry should match when ike_version=unknown (precondition allows it)"
        )
        assert "ikev1_phase1_key_exchange_failure" in ids

        # IKEv2 entries require ike_version == ikev2 — unknown does not satisfy this
        assert "ikev2_init_proposal_mismatch" not in ids, (
            "ikev2 entry should NOT match when ike_version=unknown (must be explicitly ikev2)"
        )


class TestEntryMatcherSignalPreconditions:
    """Tests for signal-based precondition evaluation."""

    def test_phase1_sa_present_true_narrows_to_phase2_entries(self, matcher):
        """When ike.phase1_sa_present=true, phase2 entries (which require it) should match."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev1"}
        signals = {"ike.phase1_sa_present": "true"}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        # Phase 2 entries require phase1_sa_present=true — they should match
        assert "ikev1_phase2_proposal_mismatch" in ids, (
            "ikev1_phase2_proposal_mismatch should match when phase1_sa_present=true"
        )
        assert "ikev1_phase2_pfs_mismatch" in ids, (
            "ikev1_phase2_pfs_mismatch should match when phase1_sa_present=true"
        )
        assert "ikev1_phase2_enc_domain_mismatch" in ids, (
            "ikev1_phase2_enc_domain_mismatch should match when phase1_sa_present=true"
        )

    def test_phase1_sa_present_false_excludes_phase2_entries(self, matcher):
        """When ike.phase1_sa_present=false, phase2 entries (which require true) should NOT match."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev1"}
        signals = {"ike.phase1_sa_present": "false"}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        # Phase 2 entries require phase1_sa_present=true, so they should be excluded
        assert "ikev1_phase2_proposal_mismatch" not in ids, (
            "ikev1_phase2_proposal_mismatch should NOT match when phase1_sa_present=false"
        )
        assert "ikev1_phase2_pfs_mismatch" not in ids, (
            "ikev1_phase2_pfs_mismatch should NOT match when phase1_sa_present=false"
        )

    def test_phase1_sa_present_true_narrows_traffic_not_matching_vpn(self, matcher):
        """traffic_not_matching_vpn requires phase1_sa_present=true — should match when present."""
        ctx = {"issue_mode": "traffic_failure"}
        signals = {"ike.phase1_sa_present": "true"}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        assert "traffic_not_matching_vpn" in ids, (
            "traffic_not_matching_vpn should match when phase1_sa_present=true and traffic_failure"
        )

    def test_traffic_not_matching_vpn_excluded_when_phase1_absent(self, matcher):
        """traffic_not_matching_vpn requires tunnel to be up — excluded when phase1=false."""
        ctx = {"issue_mode": "traffic_failure"}
        signals = {"ike.phase1_sa_present": "false"}
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        assert "traffic_not_matching_vpn" not in ids, (
            "traffic_not_matching_vpn should NOT match when phase1_sa_present=false"
        )

    def test_missing_signal_does_not_filter_entry(self, matcher):
        """When a signal used in a precondition is absent, entry should still match (unknown state)."""
        ctx = {"issue_mode": "tunnel_down", "ike_version": "ikev1"}
        signals: dict[str, str] = {}  # no phase1_sa_present signal
        results = matcher.match(ctx, signals)
        ids = {e.id for e in results}

        # Phase 2 entries have precondition on phase1_sa_present — but since signal is unknown,
        # they should NOT be excluded (we don't know phase1 is absent)
        assert "ikev1_phase2_proposal_mismatch" in ids, (
            "Phase 2 entries should match when phase1_sa_present signal is absent (unknown state)"
        )

    def test_or_precondition_works_for_ike_version(self, matcher):
        """Precondition 'ike_version == ikev1 OR ike_version == unknown' should pass for both."""
        for ike_ver in ("ikev1", "unknown"):
            ctx = {"issue_mode": "tunnel_down", "ike_version": ike_ver}
            signals: dict[str, str] = {}
            results = matcher.match(ctx, signals)
            ids = {e.id for e in results}
            assert "ikev1_phase1_proposal_mismatch" in ids, (
                f"ikev1_phase1_proposal_mismatch should match for ike_version={ike_ver}"
            )

    def test_version_filtering_works(self, matcher):
        """When product_version is specified and not in applies_to_versions, entry is excluded."""
        ctx = {
            "issue_mode": "tunnel_down",
            "ike_version": "ikev1",
            "product_version": "R77.30",  # Not in any entry's version list
        }
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        # R77.30 is not in any entry's version list — all should be excluded
        assert len(results) == 0, (
            f"Expected 0 results for unsupported version R77.30, got {len(results)}"
        )

    def test_unknown_product_version_does_not_filter(self, matcher):
        """When product_version=unknown, version filtering is skipped."""
        ctx = {
            "issue_mode": "tunnel_down",
            "ike_version": "ikev1",
            "product_version": "unknown",
        }
        signals: dict[str, str] = {}
        results = matcher.match(ctx, signals)
        # Should still get ikev1 tunnel_down entries
        assert len(results) > 0, "Should not filter any entries for unknown product version"
        ids = {e.id for e in results}
        assert "ikev1_phase1_proposal_mismatch" in ids
