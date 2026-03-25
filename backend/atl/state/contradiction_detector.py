"""Detects contradicting signals in session state."""

from atl.state.session_state import SessionState, Contradiction


# Known contradicting signal pairs
# Format: (signal_a, value_a, signal_b, value_b, description)
KNOWN_CONTRADICTIONS: list[tuple[str, str, str, str, str]] = [
    (
        "ike.phase1_sa_present",
        "true",
        "ike.phase1_sa_present",
        "false",
        "Phase 1 SA simultaneously reported as present and absent",
    ),
    (
        "ike.proposal_mismatch_detected",
        "true",
        "ike.phase1_sa_present",
        "true",
        "Proposal mismatch but Phase 1 SA exists — inconsistent",
    ),
    (
        "ipsec.phase2_sa_present",
        "true",
        "ipsec.pfs_mismatch_detected",
        "true",
        "PFS mismatch detected but Phase 2 SA established — inconsistent",
    ),
    (
        "traffic.reaches_vpn_path",
        "true",
        "traffic.reaches_vpn_path",
        "false",
        "Traffic simultaneously reported as reaching and not reaching VPN path",
    ),
    (
        "ike.phase1_sa_present",
        "false",
        "ipsec.phase2_sa_present",
        "true",
        "Phase 2 SA present but Phase 1 SA absent — Phase 2 cannot exist without Phase 1",
    ),
    (
        "ike.auth_failure_detected",
        "true",
        "ike.phase1_sa_present",
        "true",
        "Authentication failure detected but Phase 1 SA is established — inconsistent",
    ),
]


class ContradictionDetector:
    """Detects contradicting signals in session state."""

    def detect(self, state: SessionState) -> list[Contradiction]:
        """Check all observed signals for known contradictions."""
        contradictions = []
        signals = state.signals_as_values()

        for sig_a, val_a, sig_b, val_b, desc in KNOWN_CONTRADICTIONS:
            if sig_a == sig_b:
                # A signal shouldn't have two values — only possible if supersedes
                # mechanism missed it. Skip self-contradictions for now.
                continue

            actual_a = signals.get(sig_a)
            actual_b = signals.get(sig_b)

            if actual_a and actual_b:
                if actual_a.lower() == val_a.lower() and actual_b.lower() == val_b.lower():
                    contradictions.append(Contradiction(
                        signal_a_name=sig_a,
                        signal_a_value=actual_a,
                        signal_b_name=sig_b,
                        signal_b_value=actual_b,
                        description=desc,
                    ))

        return contradictions
