"""
Deterministic narrative builder for ATL degraded-mode responses.

When the LLM synthesizer is unavailable (no credits, network error, etc.),
ATL falls back to deterministic mode. Rather than emitting mechanical bullet
lists, this module builds a structured, evidence-grounded expert narrative from:

  - Which signals were found and what they indicate
  - The strength and specificity of that evidence
  - Which signals are still missing and why they matter
  - The YAML entry's interpretation_rules and confidence_guidance
  - The list of competing hypotheses that have been de-ranked

The narrative is designed to read like a TAC engineer wrote it — citing signal
names and values, explaining the reasoning chain, and giving concrete next steps.
"""

from __future__ import annotations

from typing import Optional

from atl.state.evidence_tracker import HypothesisScore


# ---------------------------------------------------------------------------
# Signal-to-prose helpers
# ---------------------------------------------------------------------------

_SIGNAL_PROSE: dict[str, dict[str, str]] = {
    "ike.proposal_mismatch_detected": {
        "true": "IKE negotiation explicitly failed with a proposal mismatch — the local and peer gateways could not agree on Phase 1 crypto parameters",
        "false": "no proposal mismatch was detected in IKE negotiation output",
    },
    "debug.no_proposal_chosen": {
        "true": "the peer returned NO_PROPOSAL_CHOSEN, confirming it rejected the local gateway's offered proposals",
        "false": "NO_PROPOSAL_CHOSEN was not seen in debug output",
    },
    "ike.phase1_sa_present": {
        "true": "an IKE Phase 1 SA is established for this peer (Phase 1 succeeded)",
        "false": "the IKE SA table shows no Phase 1 SA for this peer — Phase 1 has not completed",
    },
    "ike.phase2_sa_present": {
        "true": "an IPSec Phase 2 SA is present — Phase 2 has completed",
        "false": "no Phase 2 SA found — Phase 2 has not established",
    },
    "ike.tunnels_present": {
        "true": "VPN tunnel list shows active tunnels for this peer",
        "false": "VPN tunnel list shows no tunnels for this peer",
    },
    "ike.ikev2_init_succeeded": {
        "true": "IKEv2 IKE_SA_INIT exchange completed successfully",
        "false": "IKEv2 IKE_SA_INIT exchange did not succeed",
    },
    "ike.auth_failure_detected": {
        "true": "AUTHENTICATION_FAILED received from peer — IKEv2 IKE_AUTH phase rejected",
        "false": "no IKEv2 authentication failure detected",
    },
    "ike.psk_mismatch_suspected": {
        "true": "pre-shared key mismatch suspected — authentication failure without proposal rejection",
        "false": "no PSK mismatch indication",
    },
    "ike.dh_group_mismatch": {
        "true": "Diffie-Hellman group mismatch detected in Phase 1 proposal exchange",
    },
    "traffic.drop_detected": {
        "true": "kernel drop events observed — traffic is being discarded at the firewall",
        "false": "no kernel drop events observed",
    },
    "conn.peer_ip": {},
}

_CONFIDENCE_PROSE: dict[str, str] = {
    "high": "HIGH confidence — the collected evidence is specific and directly diagnostic",
    "medium": "MEDIUM confidence — the evidence is consistent with this hypothesis but not conclusive; additional data would confirm",
    "low": "LOW confidence — limited evidence collected so far; this hypothesis remains a candidate pending more data",
}


def _signal_to_sentence(sig: dict) -> str:
    """Convert a signal dict to a human-readable sentence fragment."""
    name = sig.get("signal_name", "")
    val = str(sig.get("value", ""))
    desc = sig.get("description", "")

    # Try rich prose from lookup table first
    prose = _SIGNAL_PROSE.get(name, {}).get(val.lower(), "")
    if prose:
        return prose

    # Fall back to description field
    if desc:
        return desc

    # Last resort: signal=value
    return f"{name}={val}"


# ---------------------------------------------------------------------------
# Core narrative builder
# ---------------------------------------------------------------------------

def build_hypothesis_rationale(
    hyp: HypothesisScore,
    rank: int,
    total_candidates: int,
    product_version: Optional[str] = None,
) -> str:
    """
    Build an expert-quality rationale paragraph for a single hypothesis.

    The output reads like a TAC engineer wrote it:
    - Opens with the diagnosis and confidence
    - Cites specific signal names and values as evidence
    - Explains what each signal means in the VPN context
    - Notes missing evidence and its diagnostic value
    - Closes with actionable interpretation guidance
    """
    parts: list[str] = []

    title = hyp.entry.title
    band = hyp.confidence_band.lower()
    score = hyp.score

    # --- Opening: diagnosis with confidence ---
    confidence_opening = {
        "high": f"The evidence strongly points to **{title}** as the root cause.",
        "medium": f"The available evidence is consistent with **{title}**, though additional data would confirm.",
        "low": f"**{title}** is a candidate hypothesis; evidence is limited so far.",
    }.get(band, f"Hypothesis: **{title}** (score={score:.1f}).")
    parts.append(confidence_opening)

    # --- Evidence paragraph ---
    if hyp.supporting_signals:
        strong_sigs = [s for s in hyp.supporting_signals if s.get("strength") == "strong"]
        moderate_sigs = [s for s in hyp.supporting_signals if s.get("strength") == "moderate"]
        weak_sigs = [s for s in hyp.supporting_signals if s.get("strength") not in ("strong", "moderate")]

        evidence_sentences: list[str] = []

        for sig in strong_sigs:
            sentence = _signal_to_sentence(sig)
            evidence_sentences.append(f"{sentence} (`{sig.get('signal_name')}={sig.get('value')}`).")

        for sig in moderate_sigs:
            sentence = _signal_to_sentence(sig)
            evidence_sentences.append(f"Additionally, {sentence} (`{sig.get('signal_name')}={sig.get('value')}`).")

        for sig in weak_sigs:
            sentence = _signal_to_sentence(sig)
            evidence_sentences.append(f"Weak indicator: {sentence} (`{sig.get('signal_name')}={sig.get('value')}`).")

        if evidence_sentences:
            parts.append("Evidence: " + " ".join(evidence_sentences))
    else:
        parts.append("No diagnostic signals have been collected yet for this session.")

    # --- Contradicting evidence ---
    if hyp.contradicting_signals:
        contra_parts: list[str] = []
        for sig in hyp.contradicting_signals:
            sentence = _signal_to_sentence(sig)
            contra_parts.append(f"{sentence} (`{sig.get('signal_name')}={sig.get('value')}`)")
        parts.append(
            "Note: some evidence works against this hypothesis — "
            + "; ".join(contra_parts)
            + ". Consider whether this hypothesis fully explains the scenario."
        )

    # --- Interpretation guidance (with version-specific callouts) ---
    rules = hyp.entry.interpretation_rules
    if rules:
        # Separate version-specific rules (contain "R8x" version references)
        import re as _re
        _ver_pattern = _re.compile(r"R8\d", _re.IGNORECASE)
        version_rules = [r for r in rules if _ver_pattern.search(r)]
        general_rules = [r for r in rules if not _ver_pattern.search(r)]

        rules_to_show = general_rules[:3]
        rules_text = " ".join(f"{r.rstrip('.')}." for r in rules_to_show)
        if rules_text:
            parts.append(f"To diagnose: {rules_text}")

        # Surface version-specific guidance when version is known
        if version_rules and product_version and product_version != "unknown":
            relevant = [r for r in version_rules if product_version[:4] in r or "R81" in r]
            if not relevant:
                relevant = version_rules[:1]
            if relevant:
                parts.append(f"Version note ({product_version}): {relevant[0]}")

    # --- Ranking context ---
    if total_candidates > 1:
        parts.append(
            f"This hypothesis ranked #{rank} out of {total_candidates} candidates "
            f"based on observed signal weight (score={score:.1f})."
        )

    # --- Confidence summary ---
    conf_desc = _CONFIDENCE_PROSE.get(band, f"{band.upper()} confidence.")
    parts.append(conf_desc)

    return "\n\n".join(parts)


def build_degraded_rationale(
    hyp: HypothesisScore,
    rank: int,
    total_candidates: int,
    reason: str,
    product_version: Optional[str] = None,
) -> str:
    """
    Build a rationale string for the degraded response path.

    In degraded mode, the analysis is fully deterministic. The output
    is structured as expert prose, not flagged as "degraded" to the user
    since the deterministic analysis is authoritative for the observed signals.
    """
    return build_hypothesis_rationale(hyp, rank, total_candidates, product_version=product_version)


def build_recommended_next_step(
    gaps: list,
    top_hypothesis: Optional[HypothesisScore],
) -> Optional[dict]:
    """
    Build a recommended_next_step dict from evidence gap analysis.

    Returns the highest-priority gap as a structured recommendation,
    with explanation of why this command is needed and what it will reveal.
    """
    if not gaps:
        return None

    best_gap = gaps[0]
    explanation_parts: list[str] = []

    if top_hypothesis:
        explanation_parts.append(
            f"To confirm or refute {top_hypothesis.entry.title}, "
            f"collect: {best_gap.evidence_name}."
        )

    if best_gap.discriminates_against:
        others = ", ".join(best_gap.discriminates_against[:2])
        explanation_parts.append(
            f"This would also help distinguish from: {others}."
        )

    # Add safety note if available
    safety_notes = getattr(top_hypothesis.entry if top_hypothesis else None, "safety_notes", [])
    if safety_notes and best_gap.command_family:
        relevant_note = next(
            (n for n in safety_notes if best_gap.command_family.replace("_", " ").split("_")[-1] in n.lower()),
            None,
        )
        if relevant_note:
            explanation_parts.append(f"Safety note: {relevant_note}")

    return {
        "command_family": best_gap.command_family,
        "rationale": " ".join(explanation_parts) if explanation_parts else best_gap.evidence_name,
        "priority": best_gap.priority,
        "safety_class": best_gap.safety_class,
    }


def build_analysis_summary(ranked_hypotheses: list[dict]) -> Optional[str]:
    """
    Build a concise one-liner summary from the ranked hypothesis list.

    Format: "{title} ({confidence} confidence). {top evidence sentence}."

    This is the "here is what I think is happening" sentence shown at the
    top of every analysis response. Readable at a glance without parsing
    the full ranked list.
    """
    if not ranked_hypotheses:
        return None

    top = ranked_hypotheses[0]
    title = top.get("label") or top.get("hypothesis_id", "unknown")
    confidence = top.get("confidence_band", top.get("confidence", "low")).upper()
    rank = top.get("rank", 1)
    total = len(ranked_hypotheses)

    # Pull the first strong supporting signal for a one-line evidence cite
    supporting = top.get("supporting_evidence", [])
    strong = next((s for s in supporting if s.get("strength") == "strong"), None)
    if strong is None and supporting:
        strong = supporting[0]

    evidence_part = ""
    if strong:
        sig_prose = _SIGNAL_PROSE.get(strong.get("signal_name", ""), {}).get(
            str(strong.get("value", "")).lower(), ""
        )
        if sig_prose:
            evidence_part = f" Evidence: {sig_prose}."
        else:
            evidence_part = f" Evidence: {strong.get('signal_name')}={strong.get('value')}."

    rank_part = f" (#{rank} of {total} candidates)" if total > 1 else ""

    return f"{title} — {confidence} confidence{rank_part}.{evidence_part}"


def build_degraded_citations(top_hypothesis: Optional[HypothesisScore]) -> list[dict]:
    """
    Build a citations list from source_references in the top hypothesis YAML entry.

    Returns structured citation dicts that reference the sk articles and
    decision tree position.
    """
    if not top_hypothesis:
        return []

    citations: list[dict] = []
    for ref in top_hypothesis.entry.source_references:
        citations.append({
            "source": ref,
            "relevance": f"Source reference for {top_hypothesis.entry.title}",
        })

    if top_hypothesis.entry.decision_tree_position:
        citations.append({
            "source": f"Decision tree: {top_hypothesis.entry.decision_tree_position}",
            "relevance": "Position in Check Point VPN troubleshooting decision tree",
        })

    return citations
