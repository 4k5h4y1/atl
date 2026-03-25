"""In-memory session state manager for ATL troubleshooting sessions."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class EnvironmentContext:
    product_version: str = "unknown"
    deployment_mode: str = "unknown"
    hostnames: list[str] = field(default_factory=list)
    device_roles_seen: list[str] = field(default_factory=list)
    environment_confidence: str = "low"


@dataclass
class TriageContext:
    peer_ip: Optional[str] = None
    issue_mode: Optional[str] = None
    ike_version: Optional[str] = None
    was_working_before: Optional[bool] = None
    change_observed: Optional[bool] = None
    change_type: Optional[str] = None
    issue_start_time: Optional[str] = None
    business_impact: Optional[str] = None


@dataclass
class Contradiction:
    signal_a_name: str
    signal_a_value: str
    signal_b_name: str
    signal_b_value: str
    description: str


@dataclass
class EvidenceGap:
    evidence_name: str
    command_family: str
    priority: str  # high, medium, low
    discriminates_against: list[str]


@dataclass
class SessionState:
    """Runtime state for a troubleshooting session, updated after each turn."""

    session_id: str
    current_turn: int = 0
    environment: EnvironmentContext = field(default_factory=EnvironmentContext)
    triage: TriageContext = field(default_factory=TriageContext)

    # Signals: keyed by signal_name, stores latest value
    observed_signals: dict[str, dict] = field(default_factory=dict)

    # History
    command_families_used: list[str] = field(default_factory=list)
    recently_recommended: list[str] = field(default_factory=list)  # last N recommendations

    # Analysis
    contradictions: list[Contradiction] = field(default_factory=list)
    evidence_gaps: list[EvidenceGap] = field(default_factory=list)

    def update_from_signals(
        self,
        signals: list,
        command_family: Optional[str] = None,
    ) -> None:
        """Integrate new signals into session state."""
        for sig in signals:
            name = sig.signal_name if hasattr(sig, "signal_name") else sig["signal_name"]
            self.observed_signals[name] = {
                "value": sig.signal_value if hasattr(sig, "signal_value") else sig["signal_value"],
                "confidence": sig.confidence if hasattr(sig, "confidence") else sig["confidence"],
                "extractor": (
                    sig.extractor
                    if hasattr(sig, "extractor")
                    else sig.get("extractor", "unknown")
                ),
            }
            # Update triage context from env signals
            if name == "conn.peer_ip" and not self.triage.peer_ip:
                self.triage.peer_ip = (
                    sig.signal_value if hasattr(sig, "signal_value") else sig["signal_value"]
                )
            if name == "env.product_version":
                val = sig.signal_value if hasattr(sig, "signal_value") else sig["signal_value"]
                self.environment.product_version = val
                self.environment.environment_confidence = "high"

        if command_family:
            if command_family not in self.command_families_used:
                self.command_families_used.append(command_family)

    def get_signal_value(self, signal_name: str) -> Optional[str]:
        """Get the current value of a signal."""
        sig = self.observed_signals.get(signal_name)
        return sig["value"] if sig else None

    def to_context_dict(self) -> dict:
        """Return a dict for the matcher and reasoning engine."""
        return {
            "issue_mode": self.triage.issue_mode,
            "ike_version": self.triage.ike_version,
            "product_version": self.environment.product_version,
            "deployment_mode": self.environment.deployment_mode,
            "was_working_before": self.triage.was_working_before,
            "peer_ip": self.triage.peer_ip,
        }

    def signals_as_values(self) -> dict[str, str]:
        """Return dict of signal_name → signal_value (strings only)."""
        return {k: v["value"] for k, v in self.observed_signals.items()}


class SessionStateManager:
    """Manages session states in memory (keyed by session_id)."""

    _states: dict[str, SessionState] = {}

    @classmethod
    def get_or_create(cls, session_id: str) -> SessionState:
        if session_id not in cls._states:
            cls._states[session_id] = SessionState(session_id=session_id)
        return cls._states[session_id]

    @classmethod
    def get(cls, session_id: str) -> Optional[SessionState]:
        return cls._states.get(session_id)

    @classmethod
    def clear(cls, session_id: str) -> None:
        cls._states.pop(session_id, None)

    @classmethod
    def clear_all(cls) -> None:
        """Clear all session states (useful for testing)."""
        cls._states.clear()
