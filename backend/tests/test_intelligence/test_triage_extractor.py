"""Tests for TriageExtractor — NL field extraction accuracy (metric A3)."""

import pytest
from atl.intelligence.triage_extractor import TriageExtractor


@pytest.fixture
def t():
    return TriageExtractor()


class TestPeerIPExtraction:
    def test_public_ip_extracted(self, t):
        r = t.extract("Tunnel to peer 203.0.113.45 is down")
        assert r.peer_ip == "203.0.113.45"
        assert r.peer_ip_confidence == "high"

    def test_private_ip_fallback(self, t):
        r = t.extract("Tunnel to 192.168.1.1 is down")
        assert r.peer_ip == "192.168.1.1"
        assert r.peer_ip_confidence == "medium"

    def test_no_ip(self, t):
        r = t.extract("The VPN tunnel is down")
        assert r.peer_ip is None


class TestIssueModeExtraction:
    def test_tunnel_down(self, t):
        r = t.extract("The tunnel went down this morning")
        assert r.issue_mode == "tunnel_down"

    def test_phase1_fail(self, t):
        r = t.extract("Phase 1 is failing with NO_PROPOSAL_CHOSEN")
        assert r.issue_mode == "tunnel_down"

    def test_traffic_failure(self, t):
        r = t.extract("Tunnel is up but traffic is not passing")
        assert r.issue_mode == "traffic_failure"

    def test_intermittent(self, t):
        r = t.extract("The tunnel keeps dropping intermittently")
        assert r.issue_mode == "intermittent"

    def test_intermittent_beats_tunnel_down(self, t):
        # "keeps dropping" is intermittent even if it says "down"
        r = t.extract("Tunnel is down intermittently, keeps dropping")
        assert r.issue_mode == "intermittent"


class TestWasWorkingBefore:
    def test_was_working(self, t):
        r = t.extract("This tunnel was working fine before the upgrade")
        assert r.was_working_before is True
        assert r.was_working_before_confidence == "high"

    def test_never_worked(self, t):
        r = t.extract("This is a brand new setup, it has never worked")
        assert r.was_working_before is False

    def test_stopped_working(self, t):
        r = t.extract("It stopped working after the firmware update")
        assert r.was_working_before is True


class TestChangeInfo:
    def test_firmware_upgrade(self, t):
        r = t.extract("We upgraded the firmware last week")
        assert r.change_observed is True
        assert r.change_type == "firmware"

    def test_firmware_not_overridden_by_remote_no_change(self, t):
        """Firmware upgrade on local side should not be negated by 'no changes on remote side'."""
        r = t.extract(
            "We did a firmware upgrade to R81.10. No changes on the remote side."
        )
        assert r.change_observed is True
        assert r.change_type == "firmware"

    def test_no_change_when_nothing_changed(self, t):
        r = t.extract("Nothing changed on either side, no changes were made")
        assert r.change_observed is False

    def test_wan_change(self, t):
        r = t.extract("We switched to a new ISP last month")
        assert r.change_observed is True
        assert r.change_type == "wan_link"

    def test_config_change(self, t):
        r = t.extract("We changed the crypto settings on our side")
        assert r.change_observed is True
        assert r.change_type == "config"

    def test_device_replacement(self, t):
        r = t.extract("We replaced the gateway hardware last week")
        assert r.change_observed is True
        assert r.change_type == "device"


class TestIKEVersion:
    def test_ikev2(self, t):
        r = t.extract("The remote end is running IKEv2")
        assert r.ike_version == "ikev2"

    def test_ikev1(self, t):
        r = t.extract("Both sides are using IKEv1")
        assert r.ike_version == "ikev1"

    def test_no_version(self, t):
        r = t.extract("The tunnel is down and we need help")
        assert r.ike_version is None


class TestProductVersion:
    def test_r8110(self, t):
        r = t.extract("Running R81.10 on the gateway")
        assert r.product_version == "R81.10"

    def test_r82(self, t):
        r = t.extract("Upgraded to R82 last week")
        assert r.product_version == "R82"

    def test_r8040(self, t):
        r = t.extract("Gateway is on R80.40")
        assert r.product_version == "R80.40"


class TestDeploymentMode:
    def test_smartcenter_is_distributed(self, t):
        r = t.extract("We have a SmartCenter management server")
        assert r.deployment_mode == "distributed"

    def test_distributed_management_setup(self, t):
        r = t.extract("We use a distributed SmartCenter management setup")
        assert r.deployment_mode == "distributed"

    def test_standalone_gateway_not_deployment_mode(self, t):
        """'standalone gateway' refers to form factor, not management mode."""
        r = t.extract("Running on a standalone Check Point gateway")
        assert r.deployment_mode is None

    def test_standalone_management_mode(self, t):
        r = t.extract("This is a standalone management setup with no separate server")
        assert r.deployment_mode == "standalone"


class TestA3AllSevenFields:
    """Validate the A3 metric: extract all 7 triage fields from a rich description."""

    def test_all_seven_fields_extracted(self, t):
        text = (
            "Our site-to-site VPN tunnel to peer 203.0.113.45 went down yesterday. "
            "It was working fine before. We did a firmware upgrade to R81.10 on our "
            "standalone Check Point gateway last week. The remote end is running IKEv2. "
            "We have a distributed SmartCenter management setup. "
            "No changes on the remote side that we know of."
        )
        r = t.extract(text)
        assert r.peer_ip == "203.0.113.45"
        assert r.issue_mode == "tunnel_down"
        assert r.was_working_before is True
        assert r.ike_version == "ikev2"
        assert r.product_version == "R81.10"
        assert r.deployment_mode == "distributed"
        assert r.change_observed is True
        assert r.change_type == "firmware"
