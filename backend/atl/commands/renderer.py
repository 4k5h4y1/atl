"""Version-aware command renderer for ATL command families."""

from typing import Optional

import structlog

logger = structlog.get_logger()


class CommandRenderer:
    """Renders version-specific commands for a given family.

    The RENDERS dict maps family → {version_key → command_template}.
    Version keys are matched in this priority order:
      1. Exact version string (e.g. "R81.10")
      2. Major version prefix (e.g. "R81")
      3. OS type key (e.g. "GAIA")
      4. "default"
    """

    RENDERS: dict[str, dict[str, str]] = {
        "inspect_phase1_state": {
            "default": "fw tab -t IKE_SA_table -s",
            "R81.10": "fw tab -t IKE_SA_table -s -f",
        },
        "inspect_phase2_state": {
            "default": "fw tab -t SADB -s",
        },
        "inspect_tunnel_list": {
            "default": "vpn tu tlist",
        },
        "collect_ike_debug": {
            "default": "vpn debug trunc",
            "R80.10": "vpn debug trunc",
        },
        "inspect_debug_log": {
            "default": (
                r"grep -i 'NO_PROPOSAL_CHOSEN\|AUTHENTICATION_FAILED\|Key Exchange'"
                r" $FWDIR/log/iked.elg | tail -20"
            ),
        },
        "inspect_system_resources": {
            "default": "cpstat os -f multi_cpu",
        },
        "collect_zdebug_drop": {
            "default": "fw ctl zdebug + drop",
        },
        "collect_fw_monitor": {
            "default": 'fw monitor -e "accept host({peer_ip});"',
        },
        "collect_tcpdump": {
            "default": "tcpdump -i eth0 -n host {peer_ip} -w /tmp/capture.pcap",
        },
        "inspect_encryption_domain": {
            "default": "vpn overlap_encdom",
        },
        "inspect_route_state": {
            "default": "ip route",
            "GAIA": "clish -c 'show route'",
        },
        "inspect_nat_traversal": {
            "default": "fw tab -t NAT_T -s",
        },
        "inspect_ikev2_state": {
            "default": "vpn debug trunc",
        },
        "inspect_vpn_match": {
            "default": "fw ctl zdebug + vpn",
        },
        "inspect_policy_rules": {
            "default": "fw tab -t fwX_allrules -s",
        },
    }

    def render(
        self,
        family: str,
        version: str = "unknown",
        context: Optional[dict[str, str]] = None,
    ) -> str:
        """Render a version-appropriate command string.

        Args:
            family: The command family name (e.g. "inspect_phase1_state").
            version: The Check Point OS version string (e.g. "R81.10").
            context: Optional dict of substitution variables (e.g. {"peer_ip": "10.1.1.1"}).

        Returns:
            A rendered command string ready to use on the gateway.

        Raises:
            KeyError: If the family is not registered in RENDERS.
        """
        if family not in self.RENDERS:
            raise KeyError(f"No render template for command family: {family!r}")

        templates = self.RENDERS[family]
        version_key = self._version_key(version, templates)
        template = templates[version_key]

        # Substitute context variables
        if context:
            try:
                return template.format(**context)
            except KeyError as exc:
                logger.warning(
                    "renderer_missing_context_variable",
                    family=family,
                    missing_key=str(exc),
                    template=template,
                )
                return template  # return unformatted if context is incomplete

        return template

    def _version_key(self, version: str, templates: dict[str, str]) -> str:
        """Return the best matching version key for a given templates dict.

        Priority:
        1. Exact match (e.g. "R81.10")
        2. Major prefix match (e.g. "R81")
        3. "GAIA" if OS type applies
        4. "default"
        """
        if version in templates:
            return version

        # Try progressively shorter prefixes
        # e.g. "R81.10" → try "R81", "R8"
        parts = version.split(".")
        for end in range(len(parts) - 1, 0, -1):
            prefix = ".".join(parts[:end])
            if prefix in templates:
                return prefix

        # Try major version only (strip dots entirely for short keys like "R81")
        major = parts[0] if parts else version
        if major in templates:
            return major

        return "default"
