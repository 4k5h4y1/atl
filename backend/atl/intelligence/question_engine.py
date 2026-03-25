"""
Smart Question Engine — generates prioritized, context-aware questions
based on what triage fields are known vs missing.
"""

from __future__ import annotations

from typing import Any, Optional

import structlog

logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Question priority table
# (field, priority, question_text, options_or_None)
# ---------------------------------------------------------------------------

TRIAGE_QUESTION_PRIORITY: list[tuple[str, int, str, Optional[list[str]]]] = [
    (
        "issue_mode", 10,
        "To choose the right diagnostic path, I need to understand the issue: "
        "Is the VPN tunnel itself completely down, traffic not flowing over an active tunnel, "
        "or is it intermittent?",
        ["Tunnel is down (Phase 1/2 failing)", "Tunnel is up but traffic not working",
         "Intermittent / flapping"],
    ),
    (
        "peer_ip", 9,
        "What is the peer IP address (the remote gateway IP) affected by this issue?",
        None,
    ),
    (
        "was_working_before", 8,
        "Was this tunnel working before, or is this a new setup that has never worked?",
        ["It was working before", "It has never worked / new setup"],
    ),
    (
        "change_observed", 7,
        "Before the issue started: was there any change on either side? "
        "(firmware update, configuration change, WAN/ISP change, hardware replacement)",
        ["Yes, there was a change", "No changes that we know of"],
    ),
    (
        "product_version", 6,
        "What is the Check Point version on the gateway? (e.g., R81.10, R82, R80.40)",
        None,
    ),
    (
        "ike_version", 5,
        "Is this tunnel using IKEv1 or IKEv2?",
        ["IKEv1", "IKEv2", "Not sure"],
    ),
    (
        "deployment_mode", 4,
        "Is this gateway standalone (no separate management server), "
        "or distributed (managed by a SmartCenter/management server)?",
        ["Standalone", "Distributed (has management server)"],
    ),
]

# Map field values to internal canonical forms
_OPTION_MAP: dict[str, dict[str, Any]] = {
    "issue_mode": {
        "tunnel is down (phase 1/2 failing)": "tunnel_down",
        "tunnel is up but traffic not working": "traffic_failure",
        "intermittent / flapping": "intermittent",
    },
    "was_working_before": {
        "it was working before": True,
        "it has never worked / new setup": False,
    },
    "change_observed": {
        "yes, there was a change": True,
        "no changes that we know of": False,
    },
    "ike_version": {
        "ikev1": "ikev1",
        "ikev2": "ikev2",
        "not sure": None,
    },
    "deployment_mode": {
        "standalone": "standalone",
        "distributed (has management server)": "distributed",
    },
}


class QuestionEngine:
    """
    Generate the next 1-2 questions to ask the engineer,
    skipping fields that can already be inferred.
    """

    def next_questions(
        self,
        known_fields: dict[str, Any],
        signals: dict[str, Any] | None = None,
        max_questions: int = 2,
    ) -> list[dict]:
        """
        Return the highest-priority questions for fields that are still unknown.

        Args:
            known_fields: dict of field_name → value (None = unknown)
            signals: optional dict of signal_name → value for inference
            max_questions: max questions to return (default 2)

        Returns:
            List of question dicts.
        """
        if signals is None:
            signals = {}

        questions: list[dict] = []
        for field, _, question_text, options in TRIAGE_QUESTION_PRIORITY:
            if len(questions) >= max_questions:
                break

            # Already known?
            if field in known_fields and known_fields[field] is not None:
                continue

            # Can we infer and skip?
            can_skip, inferred_value, inference_note = self.can_infer_skip(field, signals, known_fields)
            if can_skip:
                logger.info(
                    "question_skipped_by_inference",
                    field=field,
                    inferred_value=inferred_value,
                    note=inference_note,
                )
                continue

            questions.append(self.format_question(field, question_text, options))

        return questions

    def format_question(
        self,
        field: str,
        question_text: str,
        options: Optional[list[str]] = None,
    ) -> dict:
        """Format a question with context about why it matters."""
        why_it_matters = {
            "issue_mode": (
                "The issue type determines which diagnostic branch to follow: "
                "Phase 1/2 failure vs. traffic drops vs. stability."
            ),
            "peer_ip": (
                "The peer IP is needed to run targeted commands like 'vpn tu tlist' "
                "and filter log output to the right peer."
            ),
            "was_working_before": (
                "Knowing if it ever worked narrows the cause: configuration error "
                "vs. regression after a change."
            ),
            "change_observed": (
                "Recent changes are the most common trigger for VPN failures. "
                "Knowing this helps narrow the timeline."
            ),
            "product_version": (
                "Some issues are version-specific. The version determines which "
                "commands and workarounds apply."
            ),
            "ike_version": (
                "IKEv1 and IKEv2 have different negotiation flows and failure modes. "
                "This determines which log patterns to look for."
            ),
            "deployment_mode": (
                "Distributed deployments require checking both the gateway and management "
                "server. Some commands differ between modes."
            ),
        }.get(field, "")

        q: dict = {
            "field": field,
            "question": question_text,
            "why_it_matters": why_it_matters,
        }
        if options:
            q["options"] = options
            q["input_type"] = "choice"
        else:
            q["input_type"] = "text"

        return q

    def can_infer_skip(
        self,
        field: str,
        signals: dict[str, Any],
        known_fields: dict[str, Any] | None = None,
    ) -> tuple[bool, Optional[Any], str]:
        """
        Can we skip asking this question because we can infer the answer?

        Returns: (can_skip, inferred_value, inference_note)
        """
        if known_fields is None:
            known_fields = {}

        if field == "ike_version":
            # If we saw phase1 packet markers, it's IKEv1
            if signals.get("debug.ike_version") == "ikev1":
                return True, "ikev1", "Inferred from IKEv1 Phase 1 packet markers in log"
            if signals.get("debug.ike_version") == "ikev2":
                return True, "ikev2", "Inferred from IKEv2 SA_INIT markers in log"

        if field == "issue_mode":
            # If tunnel count is 0 and no phase1 SA, it's tunnel_down
            tunnel_count = signals.get("ike.tunnel_count")
            phase1_sa = signals.get("ike.phase1_sa_present")
            if tunnel_count == "0" and phase1_sa == "false":
                return True, "tunnel_down", "Inferred: no tunnels and no Phase 1 SA"
            # If tunnel is present but zdebug drops seen, traffic_failure
            if signals.get("ike.tunnels_present") == "true" and signals.get("debug.drop_reason"):
                return True, "traffic_failure", "Inferred: tunnel up but drops detected"

        if field == "deployment_mode":
            # If transcript shows env.deployment_mode signal
            env_mode = signals.get("env.deployment_mode")
            if env_mode:
                return True, env_mode, f"Inferred from transcript environment signal: {env_mode}"

        if field == "product_version":
            env_ver = signals.get("env.product_version")
            if env_ver and env_ver != "unknown":
                return True, env_ver, f"Inferred from transcript: {env_ver}"

        return False, None, ""

    async def next_questions_llm(
        self,
        known_fields: dict[str, Any],
        signals: dict[str, Any] | None = None,
        hypotheses: list[dict] | None = None,
        max_questions: int = 2,
    ) -> list[dict]:
        """
        Generate context-aware follow-up questions via LLM.
        Falls back to deterministic next_questions() if LLM fails.
        """
        import json
        import re
        from atl.llm.client import LLMClient
        from atl.llm.errors import LLMError

        signals = signals or {}
        known_text = "\n".join(f"  - {k}: {v}" for k, v in known_fields.items() if v is not None)
        unknown_fields = [k for k, v in known_fields.items() if v is None]
        signal_text = "\n".join(f"  - {k}: {v}" for k, v in signals.items()) if signals else ""
        hyp_text = "\n".join(
            f"  - {h.get('title', h.get('label', '?'))} (confidence: {h.get('confidence_band', '?')})"
            for h in (hypotheses or [])[:3]
        ) or "  (no hypotheses yet)"

        prompt = f"""You are ATL's diagnostic question engine for Check Point VPN troubleshooting.

Given the current diagnostic state, generate the {max_questions} most useful follow-up questions.

KNOWN TRIAGE FIELDS:
{known_text or '  (none yet)'}

UNKNOWN FIELDS: {', '.join(unknown_fields) if unknown_fields else 'all known'}

EXTRACTED SIGNALS:
{signal_text or '  (none yet)'}

CURRENT HYPOTHESES:
{hyp_text}

RULES:
1. Ask the question that will MOST discriminate between competing hypotheses
2. Prefer questions whose answers could eliminate hypotheses or confirm the top one
3. If no hypotheses exist, ask for the most critical missing triage field
4. Make questions specific and actionable — not vague
5. Include WHY this question matters for the diagnosis
6. Return ONLY a valid JSON array, no prose

OUTPUT FORMAT (return exactly this JSON array):
[
  {{
    "field": "<triage_field_name or custom>",
    "question": "<the question to ask>",
    "why_it_matters": "<1 sentence explaining diagnostic value>",
    "options": ["<option1>", "<option2>"],
    "input_type": "choice"
  }}
]

If the question has no fixed options, use: "options": null, "input_type": "text"
"""

        try:
            client = LLMClient()
            resp = await client.complete(
                system="You generate diagnostic follow-up questions for Check Point VPN troubleshooting. Return only a JSON array.",
                user=prompt,
                max_tokens=800,
            )
            text = resp.text.strip()

            # Try direct parse
            try:
                questions = json.loads(text)
            except json.JSONDecodeError:
                # Extract array from code block or inline
                match = re.search(r'\[.*\]', text, re.DOTALL)
                if match:
                    questions = json.loads(match.group(0))
                else:
                    raise ValueError("No JSON array in LLM response")

            if isinstance(questions, list) and len(questions) > 0:
                logger.info("question_engine.llm_success", count=len(questions))
                return questions[:max_questions]

        except (LLMError, Exception) as exc:  # noqa: BLE001
            logger.warning("question_engine.llm_fallback", error=str(exc))

        # Fallback to deterministic
        return self.next_questions(known_fields, signals, max_questions)

    def parse_answer(self, field: str, answer: str) -> Any:
        """
        Parse a user answer string into the canonical value for the field.
        Returns the raw answer if no mapping exists.
        """
        mapping = _OPTION_MAP.get(field, {})
        normalized = answer.strip().lower()
        return mapping.get(normalized, answer.strip())
