# ADR-004: Constrained LLM Synthesis

## Status
Accepted

## Context
ATL uses an LLM (Claude) to synthesize the final analysis. The risk was that unconstrained LLM output could hallucinate issue classes, invent commands, or produce inconsistent confidence ratings.

## Decision
The LLM receives a constrained prompt that includes:
- Pre-ranked candidates (deterministic)
- Observed signals with confidence
- Approved command families list (only these can be recommended)
- Strict output schema (JSON, validated before display)

The LLM cannot rank hypotheses independently — it explains and synthesizes pre-ranked candidates.

## Rationale
- Keeps LLM output grounded in evidence already in the session
- Pre-ranking ensures the LLM cannot surface hypotheses that don't match session context
- Schema enforcement prevents free-form output from reaching the UI
- One retry on validation failure before falling back to a degraded response
- Degraded response still shows deterministic hypotheses — the system doesn't fail silently

## Consequences
- Prompt engineering is critical — changes to the prompt must be tested against benchmark
- The output validator is a mandatory step before any recommendation is shown
- LLM latency adds to response time (p50 target: <5s including LLM call)
