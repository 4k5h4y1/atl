"""
Conversational Context Manager — tracks triage field state and evidence
across multiple messages in an ATL diagnostic conversation.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

import structlog

logger = structlog.get_logger(__name__)

# Priority order for "what is missing"
_REQUIRED_FIELDS = [
    "issue_mode",
    "peer_ip",
    "was_working_before",
    "product_version",
    "ike_version",
    "deployment_mode",
    "change_observed",
]

# Confidence level ordering
_CONFIDENCE_ORDER = {"high": 3, "medium": 2, "low": 1, "unknown": 0}


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class TriageField:
    field_name: str
    value: Optional[Any] = None
    confidence: str = "unknown"   # "high", "medium", "low", "unknown"
    source: str = "unknown"       # "user_stated", "inferred", "extracted_from_log", "extracted_from_transcript"
    confirmed_by_user: bool = False
    last_updated: Optional[datetime] = None


@dataclass
class InputRecord:
    input_id: str
    raw_content: str
    classification: Any   # InputClassification
    signals_extracted: list[dict]
    triage_updates: dict[str, TriageField]
    timestamp: datetime


@dataclass
class ConversationContext:
    session_id: str

    triage_fields: dict[str, TriageField] = field(default_factory=dict)
    inputs_received: list[InputRecord] = field(default_factory=list)
    questions_asked: list[dict] = field(default_factory=list)

    @property
    def has_minimum_context(self) -> bool:
        """True if we have log/transcript signals OR sufficient triage context."""
        has_signal_evidence = len(self.inputs_received) > 0 and any(
            len(inp.signals_extracted) > 0 for inp in self.inputs_received
        )
        # Count how many triage fields have actual values (not None)
        known_triage_count = sum(
            1 for f in self.triage_fields.values() if f.value is not None
        )
        # Allow analysis with >= 3 confirmed triage fields even without log signals
        has_triage_context = known_triage_count >= 3
        return has_signal_evidence or has_triage_context

    @property
    def can_produce_hypotheses(self) -> bool:
        return self.has_minimum_context

    def what_do_we_know(self) -> dict:
        """Return all known triage fields with their confidence."""
        return {
            name: {
                "value": tf.value,
                "confidence": tf.confidence,
                "source": tf.source,
                "confirmed": tf.confirmed_by_user,
            }
            for name, tf in self.triage_fields.items()
            if tf.value is not None
        }

    def what_is_missing(self) -> list[str]:
        """Return list of unknown triage fields, priority ordered."""
        return [
            f for f in _REQUIRED_FIELDS
            if not self.triage_fields.get(f) or self.triage_fields[f].value is None
        ]

    def known_as_dict(self) -> dict[str, Any]:
        """Return field_name → value for known fields (useful for question engine)."""
        return {
            name: tf.value
            for name, tf in self.triage_fields.items()
        }

    def all_signals(self) -> dict[str, Any]:
        """Merge all signal dicts from all input records."""
        merged: dict[str, Any] = {}
        for inp in self.inputs_received:
            for sig in inp.signals_extracted:
                merged[sig["signal_name"]] = sig["signal_value"]
        return merged

    def update_from_triage_extraction(
        self, extracted: Any, source: str = "extracted_from_log"
    ) -> dict[str, TriageField]:
        """
        Merge extracted triage fields into context.
        Prefer higher confidence values.
        Returns dict of fields that were actually updated.
        """
        updates: dict[str, TriageField] = {}
        now = datetime.now(timezone.utc)

        # Build mapping from ExtractedTriageFields to field updates
        field_map = self._extract_field_map(extracted)

        for field_name, (value, confidence) in field_map.items():
            if value is None:
                continue
            existing = self.triage_fields.get(field_name)
            existing_conf_rank = _CONFIDENCE_ORDER.get(
                existing.confidence if existing else "unknown", 0
            )
            new_conf_rank = _CONFIDENCE_ORDER.get(confidence, 0)

            if existing is None or new_conf_rank >= existing_conf_rank:
                tf = TriageField(
                    field_name=field_name,
                    value=value,
                    confidence=confidence,
                    source=source,
                    last_updated=now,
                )
                self.triage_fields[field_name] = tf
                updates[field_name] = tf
                logger.info(
                    "triage_field_updated",
                    session_id=self.session_id,
                    field=field_name,
                    value=value,
                    confidence=confidence,
                    source=source,
                )

        return updates

    def update_from_user_answer(self, field_name: str, value: Any) -> TriageField:
        """Update a single field from a user's direct answer (highest confidence)."""
        now = datetime.now(timezone.utc)
        tf = TriageField(
            field_name=field_name,
            value=value,
            confidence="high",
            source="user_stated",
            confirmed_by_user=True,
            last_updated=now,
        )
        self.triage_fields[field_name] = tf
        logger.info(
            "triage_field_user_stated",
            session_id=self.session_id,
            field=field_name,
            value=value,
        )
        return tf

    def add_input_record(self, record: InputRecord) -> None:
        """Add a processed input to the conversation history."""
        self.inputs_received.append(record)

    def add_question_asked(self, question: dict) -> None:
        """Track questions that have been asked."""
        self.questions_asked.append(question)

    def get_summary(self) -> dict:
        """Structured summary of everything ATL currently knows."""
        return {
            "session_id": self.session_id,
            "inputs_received": len(self.inputs_received),
            "triage_fields_known": len(self.what_do_we_know()),
            "triage_fields_missing": self.what_is_missing(),
            "known": self.what_do_we_know(),
            "has_minimum_context": self.has_minimum_context,
            "can_produce_hypotheses": self.can_produce_hypotheses,
            "total_signals": sum(
                len(inp.signals_extracted) for inp in self.inputs_received
            ),
            "questions_asked": len(self.questions_asked),
        }

    def _extract_field_map(self, extracted: Any) -> dict[str, tuple[Any, str]]:
        """Map from ExtractedTriageFields attributes to (value, confidence) pairs."""
        field_map: dict[str, tuple[Any, str]] = {}

        def _add(name: str, value: Any, conf: str) -> None:
            if value is not None:
                field_map[name] = (value, conf)

        # Handle ExtractedTriageFields (from triage_extractor)
        if hasattr(extracted, "peer_ip"):
            _add("peer_ip", extracted.peer_ip, extracted.peer_ip_confidence)
            _add("issue_mode", extracted.issue_mode, extracted.issue_mode_confidence)
            _add("was_working_before", extracted.was_working_before, extracted.was_working_before_confidence)
            _add("ike_version", extracted.ike_version, extracted.ike_version_confidence)
            _add("product_version", extracted.product_version, extracted.product_version_confidence)
            _add("deployment_mode", extracted.deployment_mode, extracted.deployment_mode_confidence)
            if extracted.change_observed is not None:
                _add("change_observed", extracted.change_observed, extracted.change_confidence)
            if extracted.change_type:
                _add("change_type", extracted.change_type, extracted.change_confidence)

        # Handle InputClassification extractable_triage_fields (dict)
        elif isinstance(extracted, dict):
            for k, v in extracted.items():
                _add(k, v, "medium")  # dict-sourced fields get medium confidence

        return field_map


# ---------------------------------------------------------------------------
# In-memory store (same pattern as SessionStateManager)
# ---------------------------------------------------------------------------

class ConversationContextManager:
    _store: dict[str, ConversationContext] = {}

    @classmethod
    def get_or_create(cls, session_id: str) -> ConversationContext:
        if session_id not in cls._store:
            cls._store[session_id] = ConversationContext(session_id=session_id)
        return cls._store[session_id]

    @classmethod
    def get(cls, session_id: str) -> Optional[ConversationContext]:
        return cls._store.get(session_id)

    @classmethod
    def clear(cls, session_id: str) -> None:
        cls._store.pop(session_id, None)

    @classmethod
    def clear_all(cls) -> None:
        cls._store.clear()


def make_input_record(
    raw_content: str,
    classification: Any,
    signals_extracted: list[dict],
    triage_updates: dict[str, TriageField],
) -> InputRecord:
    """Convenience factory for InputRecord."""
    return InputRecord(
        input_id=str(uuid.uuid4()),
        raw_content=raw_content,
        classification=classification,
        signals_extracted=signals_extracted,
        triage_updates=triage_updates,
        timestamp=datetime.now(timezone.utc),
    )
