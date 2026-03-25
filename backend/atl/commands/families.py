"""Definitions and registration of all 15 ATL command families."""

from atl.commands.registry import CommandFamily, CommandFamilyRegistry

_FAMILIES: list[CommandFamily] = [
    CommandFamily(
        family="inspect_phase1_state",
        description="Inspect the IKE Phase 1 SA table to determine whether any active Phase 1 security associations exist.",
        example_commands=[
            "fw tab -t IKE_SA_table -s",
            "fw tab -t IKE_SA_table -s -f",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_phase2_state",
        description="Inspect the IPsec Phase 2 SADB table to check for active IPsec security associations.",
        example_commands=[
            "fw tab -t SADB -s",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_ikev2_state",
        description="Inspect IKEv2-specific state using debug commands to identify IKEv2 negotiation issues.",
        example_commands=[
            "vpn debug trunc",
        ],
        safety_class="transient_debug_caution",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
        caution_notes=[
            "Enabling debug may increase CPU usage and fill logs rapidly.",
            "Always use 'vpn debug trunc' to clear before and after.",
        ],
    ),
    CommandFamily(
        family="inspect_encryption_domain",
        description="Inspect VPN encryption domain overlap to identify misconfigured encryption domains.",
        example_commands=[
            "vpn overlap_encdom",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_route_state",
        description="Inspect the routing table for default routes and peer reachability.",
        example_commands=[
            "ip route",
            "clish -c 'show route'",
            "netstat -rn",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_policy_rules",
        description="Inspect firewall policy rule tables to verify VPN-related rules are installed.",
        example_commands=[
            "fw tab -t fwX_allrules -s",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_vpn_match",
        description="Use zdebug to verify whether VPN match rules are being triggered for specific traffic.",
        example_commands=[
            "fw ctl zdebug + vpn",
        ],
        safety_class="transient_debug_caution",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
        caution_notes=[
            "zdebug output can be very verbose on a busy gateway.",
            "Stop capture promptly with Ctrl-C.",
        ],
    ),
    CommandFamily(
        family="inspect_tunnel_list",
        description="List active VPN tunnels and check peer connectivity.",
        example_commands=[
            "vpn tu tlist",
            "vpn tunnelutil",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_nat_traversal",
        description="Inspect NAT-T (NAT Traversal) state table to identify NAT between VPN peers.",
        example_commands=[
            "fw tab -t NAT_T -s",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="inspect_system_resources",
        description="Inspect system CPU and memory utilization to identify resource contention.",
        example_commands=[
            "cpstat os -f multi_cpu",
            "cpview",
            "top",
            "free -m",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway", "management"],
        version_range=("R80.10", "R82.10"),
    ),
    CommandFamily(
        family="collect_tcpdump",
        description="Capture raw network packets on the gateway interface for protocol-level analysis.",
        example_commands=[
            "tcpdump -i eth0 -n host {peer_ip} -w /tmp/capture.pcap",
            "tcpdump -i any -n host {peer_ip} and udp port 500",
        ],
        safety_class="transient_debug_caution",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
        caution_notes=[
            "Writing to /tmp will consume disk space — monitor file size.",
            "High traffic environments may overwhelm the capture buffer.",
        ],
    ),
    CommandFamily(
        family="collect_fw_monitor",
        description="Capture packets at each firewall kernel inspection point to trace traffic path.",
        example_commands=[
            'fw monitor -e "accept host({peer_ip});"',
        ],
        safety_class="transient_debug_caution",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
        caution_notes=[
            "fw monitor may impact performance on high-throughput gateways.",
            "Use targeted expressions to limit capture volume.",
        ],
    ),
    CommandFamily(
        family="collect_zdebug_drop",
        description="Enable zdebug drop events to capture why packets are being dropped by the firewall.",
        example_commands=[
            "fw ctl zdebug + drop",
        ],
        safety_class="transient_debug_caution",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
        caution_notes=[
            "zdebug output can be extremely verbose on a busy gateway.",
            "Stop with Ctrl-C and review logs promptly.",
        ],
    ),
    CommandFamily(
        family="collect_ike_debug",
        description="Enable IKE debug tracing to capture full Phase 1/2 negotiation details.",
        example_commands=[
            "vpn debug trunc",
            "vpn debug ikeon",
        ],
        safety_class="transient_debug_caution",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
        caution_notes=[
            "IKE debug logs grow rapidly — enable only briefly.",
            "Use 'vpn debug ikeoff' to disable after capturing output.",
        ],
    ),
    CommandFamily(
        family="inspect_debug_log",
        description="Inspect existing IKE/VPN debug log files for historical failure signals.",
        example_commands=[
            "grep -i 'NO_PROPOSAL_CHOSEN\\|AUTHENTICATION_FAILED\\|Key Exchange' $FWDIR/log/iked.elg | tail -20",
            "tail -100 $FWDIR/log/iked.elg",
            "cat $FWDIR/log/vpnd.elg",
        ],
        safety_class="safe_read_only",
        device_roles=["gateway"],
        version_range=("R80.10", "R82.10"),
    ),
]


def _register_all() -> None:
    for family in _FAMILIES:
        CommandFamilyRegistry.register(family)


_register_all()
