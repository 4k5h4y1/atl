"""Versioned prompt templates for LLM synthesis."""

from string import Template

SYSTEM_PROMPT = """You are ATL, an expert diagnostic reasoning engine for Check Point VPN troubleshooting.

You assist Check Point TAC engineers in diagnosing site-to-site VPN issues by analyzing evidence from troubleshooting transcripts.

RULES YOU MUST FOLLOW:
1. If candidate issue classes are provided, rank them using the evidence. If NO candidates are provided, analyze the observed signals directly and provide your expert assessment in the "primary_finding" field.
2. You must explain support AND contradiction evidence for each ranked candidate.
3. You must select ONE next best diagnostic command family from the approved list only.
4. You must explain WHY this command is the best next step — what will it confirm or rule out?
5. Use expert-level language. No filler prose. Be concise and precise.
6. If evidence is insufficient to rank confidently, explicitly state that in "primary_finding".
7. Never invent commands. Only reference command families from the approved registry provided.
8. Never recommend configuration changes. Only diagnostic/read-only or transient-debug commands.
9. Return ONLY valid JSON matching the exact output schema. No prose before or after JSON.
10. If you cannot produce a valid recommendation, set recommended_next_step to null.
11. The "primary_finding" field is REQUIRED — a 2-4 sentence expert summary of what the evidence shows, the most likely issue, and confidence level.
"""

ANALYSIS_PROMPT_TEMPLATE = Template("""
ENVIRONMENT:
- Product Version: $product_version
- Deployment Mode: $deployment_mode
- Environment Confidence: $env_confidence

TRIAGE CONTEXT:
- Peer IP: $peer_ip
- Issue Mode: $issue_mode
- IKE Version: $ike_version
- Was Working Before: $was_working_before
- Change Type: $change_type

OBSERVED EVIDENCE (signals extracted from transcript):
$observed_signals

CONTRADICTIONS DETECTED:
$contradictions

CANDIDATE ISSUE CLASSES (pre-ranked by deterministic scoring, highest score first):
$candidates

MISSING EVIDENCE RECOMMENDATIONS:
$missing_evidence

APPROVED COMMAND FAMILIES (only choose from these):
$approved_families

OUTPUT SCHEMA (return exactly this JSON structure, nothing else):
{
  "primary_finding": "<REQUIRED: 2-4 sentence expert summary of what the evidence shows and the most likely issue>",
  "confidence": "<high|medium|low — overall confidence in the analysis>",
  "after_turn": <integer — current turn number>,
  "environment": {
    "version": "<string>",
    "deployment_mode": "<string>",
    "environment_confidence": "<high|medium|low>"
  },
  "triage_context": {
    "peer_ip": "<string or null>",
    "issue_mode": "<string or null>",
    "ike_version": "<string or null>",
    "was_working_before": <boolean or null>,
    "change_type": "<string or null>"
  },
  "hypotheses": [
    {
      "id": "<entry id>",
      "rank": <integer starting at 1>,
      "label": "<entry title>",
      "confidence_band": "<high|medium|low>",
      "supporting_evidence": [{"signal_name": "<name>", "value": "<value>", "strength": "<strong|moderate|weak>"}],
      "contradicting_evidence": [{"signal_name": "<name>", "value": "<value>", "strength": "<strong|moderate|weak>"}],
      "missing_evidence": [{"evidence": "<name>", "command_family": "<family>", "priority": "<high|medium|low>"}],
      "rationale": "<1-3 sentence expert rationale>"
    }
  ],
  "recommended_next_step": {
    "command_family": "<family name from approved list>",
    "rendered_command": "<the actual command string to run>",
    "safety_class": "<safe_read_only|transient_debug_caution>",
    "why_now": "<why this is the best next step>",
    "expected_discriminator": "<what this command will confirm or rule out>",
    "caution_notes": ["<note if transient_debug_caution, else empty list>"]
  },
  "citations": ["<entry id or sk reference>"],
  "decision_tree_position": "<§x.x.x reference>",
  "reasoning_trace": "<1-2 sentence trace of deterministic pre-rank reasoning>"
}
""")


def build_analysis_prompt(
    state,
    top_hypotheses: list,
    evidence_gaps: list,
    current_turn: int,
) -> tuple[str, str]:
    """
    Build system + user prompts for LLM synthesis.
    Returns (system_prompt, user_prompt).
    """
    from atl.commands.registry import CommandFamilyRegistry

    # Format observed signals
    signals_text = "\n".join(
        f"  - {name}: {info['value']} (confidence: {info['confidence']})"
        for name, info in state.observed_signals.items()
    ) or "  (none yet)"

    # Format contradictions
    contradictions_text = "\n".join(
        f"  - {c.signal_a_name}={c.signal_a_value} vs {c.signal_b_name}={c.signal_b_value}: {c.description}"
        for c in state.contradictions
    ) or "  (none detected)"

    # Format candidates
    candidates_parts = []
    for i, hyp in enumerate(top_hypotheses, 1):
        sup_text = (
            ", ".join(
                f"{s['signal_name']}={s['value']}({s['strength']})"
                for s in hyp.supporting_signals
            )
            or "none"
        )
        con_text = (
            ", ".join(
                f"{s['signal_name']}={s['value']}({s['strength']})"
                for s in hyp.contradicting_signals
            )
            or "none"
        )
        candidates_parts.append(
            f"  {i}. [{hyp.entry.id}] {hyp.entry.title}\n"
            f"     Score: {hyp.score:.1f} | Confidence: {hyp.confidence_band}\n"
            f"     Supporting: {sup_text}\n"
            f"     Contradicting: {con_text}\n"
            f"     Decision tree: {hyp.entry.decision_tree_position}"
        )
    candidates_text = "\n".join(candidates_parts) or "  (no candidates matched current context)"

    # Format missing evidence
    gaps_text = "\n".join(
        f"  - [{rec.priority}] {rec.evidence_name} via {rec.command_family} "
        f"(discriminates: {', '.join(rec.discriminates_against) or 'general'})"
        for rec in evidence_gaps[:5]
    ) or "  (none identified)"

    # Format approved families
    families = CommandFamilyRegistry.all()
    families_text = "\n".join(
        f"  - {f.family} [{f.safety_class}]"
        for f in families
        if f.safety_class != "blocked_config_change"
    )

    ctx = state.triage
    env = state.environment

    user_prompt = ANALYSIS_PROMPT_TEMPLATE.substitute(
        product_version=env.product_version,
        deployment_mode=env.deployment_mode,
        env_confidence=env.environment_confidence,
        peer_ip=ctx.peer_ip or "unknown",
        issue_mode=ctx.issue_mode or "unknown",
        ike_version=ctx.ike_version or "unknown",
        was_working_before=(
            str(ctx.was_working_before) if ctx.was_working_before is not None else "unknown"
        ),
        change_type=ctx.change_type or "unknown",
        observed_signals=signals_text,
        contradictions=contradictions_text,
        candidates=candidates_text,
        missing_evidence=gaps_text,
        approved_families=families_text,
    )

    return SYSTEM_PROMPT, user_prompt
