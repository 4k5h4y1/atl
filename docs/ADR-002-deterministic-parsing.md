# ADR-002: Deterministic Parsing First

## Status
Accepted

## Context
ATL needs to extract structured signals from Check Point CLI output (IKE SA tables, debug logs, tunnel lists, etc.). The options were:
1. Use an LLM to parse raw output
2. Use deterministic regex/rule-based parsers
3. Hybrid: deterministic first, LLM fallback

## Decision
Deterministic parsing is the primary method. LLMs are not used for primary signal extraction.

## Rationale
- CLI output is highly structured and amenable to regex parsing
- LLM parsing introduces hallucination risk — a fabricated signal could mislead diagnosis
- Deterministic parsers are testable with golden fixtures
- Parser failures are predictable and degrade gracefully (Tier 3: raw content preserved)
- Version-specific parsing behavior is explicit and auditable

## Consequences
- Each supported command family requires a parser implementation
- New Check Point versions may require parser updates
- Unsupported output is preserved as Tier 3 (raw, no signals) rather than guessed
- Parser accuracy is measurable via benchmark
