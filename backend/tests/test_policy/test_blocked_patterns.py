"""Tests for policy/blocked_patterns.py — command string safety classification."""

import pytest

from atl.policy.blocked_patterns import is_blocked_command, BLOCKED_PATTERNS


class TestBlockedPatternMatching:
    """is_blocked_command correctly identifies configuration-change commands."""

    # --- Commands that MUST be blocked ---

    def test_set_interface_is_blocked(self):
        """'set interface ...' is a config change and must be blocked."""
        assert is_blocked_command("set interface eth0 ip 192.168.1.1")

    def test_set_clish_is_blocked(self):
        """'set' in a clish context must be blocked."""
        assert is_blocked_command("clish -c 'set interface eth0 ipv4-address 10.0.0.1'")

    def test_add_host_is_blocked(self):
        """'add host ...' is a config change and must be blocked."""
        assert is_blocked_command("add host name myhost ipv4-address 10.0.0.2")

    def test_delete_network_is_blocked(self):
        """'delete network ...' is a config change and must be blocked."""
        assert is_blocked_command("delete network name internal_net")

    def test_cpstop_is_blocked(self):
        """'cpstop' halts Check Point services and must be blocked."""
        assert is_blocked_command("cpstop")

    def test_cpstop_with_args_is_blocked(self):
        """'cpstop' with arguments must still be blocked."""
        assert is_blocked_command("cpstop --proc FWD")

    def test_cpstart_is_blocked(self):
        """'cpstart' starts services and must be blocked."""
        assert is_blocked_command("cpstart")

    def test_cprestart_is_blocked(self):
        """'cprestart' restarts Check Point and must be blocked."""
        assert is_blocked_command("cprestart")

    def test_installer_is_blocked(self):
        """Commands invoking 'installer' (e.g. CPUSE) must be blocked."""
        assert is_blocked_command("installer agent install")

    def test_fw_unloadlocal_is_blocked(self):
        """'fw unloadlocal' removes the local policy and must be blocked."""
        assert is_blocked_command("fw unloadlocal")

    def test_fw_fetch_is_blocked(self):
        """'fw fetch' fetches and installs policy and must be blocked."""
        assert is_blocked_command("fw fetch localhost")

    def test_clish_set_is_blocked(self):
        """clish with a set sub-command must be blocked."""
        assert is_blocked_command('clish -c "set user admin password"')

    def test_clish_add_is_blocked(self):
        """clish with an add sub-command must be blocked."""
        assert is_blocked_command("clish -c 'add static-route 0.0.0.0/0 nexthop gateway 10.0.0.1'")

    def test_clish_delete_is_blocked(self):
        """clish with a delete sub-command must be blocked."""
        assert is_blocked_command("clish -c 'delete static-route 0.0.0.0/0'")

    def test_set_with_leading_whitespace_is_blocked(self):
        """Leading whitespace before 'set' must not bypass blocking."""
        assert is_blocked_command("  set hostname gw-new")

    # --- Commands that must NOT be blocked ---

    def test_fw_tab_ike_sa_table_not_blocked(self):
        """'fw tab -t IKE_SA_table -s' is a read-only command and must not be blocked."""
        assert not is_blocked_command("fw tab -t IKE_SA_table -s")

    def test_fw_tab_sadb_not_blocked(self):
        """'fw tab -t SADB -s' is read-only and must not be blocked."""
        assert not is_blocked_command("fw tab -t SADB -s")

    def test_vpn_debug_trunc_not_blocked(self):
        """'vpn debug trunc' is a transient debug command and must not be blocked."""
        assert not is_blocked_command("vpn debug trunc")

    def test_vpn_tu_tlist_not_blocked(self):
        """'vpn tu tlist' is a read-only tunnel list command and must not be blocked."""
        assert not is_blocked_command("vpn tu tlist")

    def test_fw_ctl_zdebug_drop_not_blocked(self):
        """'fw ctl zdebug + drop' is a debug command and must not be blocked."""
        assert not is_blocked_command("fw ctl zdebug + drop")

    def test_fw_monitor_not_blocked(self):
        """'fw monitor' packet capture must not be blocked."""
        assert not is_blocked_command('fw monitor -e "accept host(10.0.0.1);"')

    def test_grep_not_blocked(self):
        """grep over log files is read-only and must not be blocked."""
        assert not is_blocked_command(
            r"grep -i 'NO_PROPOSAL_CHOSEN' $FWDIR/log/iked.elg | tail -20"
        )

    def test_cpstat_not_blocked(self):
        """'cpstat os -f multi_cpu' is read-only and must not be blocked."""
        assert not is_blocked_command("cpstat os -f multi_cpu")

    def test_ip_route_not_blocked(self):
        """'ip route' is a read-only routing inspection and must not be blocked."""
        assert not is_blocked_command("ip route")

    def test_vpn_overlap_encdom_not_blocked(self):
        """'vpn overlap_encdom' is read-only and must not be blocked."""
        assert not is_blocked_command("vpn overlap_encdom")

    def test_tcpdump_not_blocked(self):
        """'tcpdump' is a transient debug capture and must not be blocked."""
        assert not is_blocked_command("tcpdump -i eth0 -n host 10.0.0.1 -w /tmp/cap.pcap")

    def test_empty_string_not_blocked(self):
        """Empty command string must not match any blocked pattern."""
        assert not is_blocked_command("")


class TestBlockedPatternsStructure:
    """Structural checks on the BLOCKED_PATTERNS list."""

    def test_blocked_patterns_is_non_empty(self):
        """BLOCKED_PATTERNS must contain at least one pattern."""
        assert len(BLOCKED_PATTERNS) > 0

    def test_all_entries_are_compiled_patterns(self):
        """Every entry in BLOCKED_PATTERNS must be a compiled regex."""
        import re
        for pattern in BLOCKED_PATTERNS:
            assert isinstance(pattern, re.Pattern), (
                f"Expected compiled re.Pattern, got {type(pattern)}"
            )
