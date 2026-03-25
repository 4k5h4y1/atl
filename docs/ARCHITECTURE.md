# ATL Architecture

## Overview
ATL is a replay-first, evidence-driven diagnostic copilot for Check Point VPN TAC engineers.

## Pipeline

```
Transcript Ingestion
↓ TranscriptCleaner + TranscriptSegmenter
Canonical Session (PostgreSQL)
↓ ParserDispatcher → ExtractedSignals
Session State (in-memory, mirrored to DB)
↓ Preranker (deterministic, no LLM)
Ranked Hypotheses
↓ EvidenceGapAnalyzer
Missing Evidence List
↓ LLMSynthesizer (constrained, schema-enforced)
HypothesisSnapshot
↓ OutputValidator + PolicyLayer
Validated Output → UI
```

## Key Design Decisions

1. **Deterministic pre-ranking before LLM** — The LLM only synthesizes and explains. It never ranks hypotheses on its own. The Preranker scores all matching entries deterministically before the LLM is called.

2. **Command family registry** — LLM cannot invent commands. Every recommendation must reference a family in the registry. The renderer produces version-appropriate command strings.

3. **Safety class enforcement** — `safe_read_only`, `transient_debug_caution`, and `blocked_config_change` are enforced at the policy layer. Config change commands are never surfaced.

4. **18 structured YAML troubleshooting entries** — Primary diagnostic knowledge. Each entry models one node in the expert decision tree (§3 of the build prompt).

5. **Parser maturity tiers (Tier 1/2/3)** — Graceful degradation when parsers fail. Unparsed output is preserved. Downstream confidence is reduced, not broken.

6. **No automated remediation** — ATL recommends diagnostic actions only. It never recommends `set`, `add`, `delete`, or any persistent config change.

## Component Map

| Directory | Purpose |
|---|---|
| `atl/ingestion/` | Transcript cleaning, segmentation, metadata extraction |
| `atl/parsers/` | Deterministic signal extraction from CLI output |
| `atl/commands/` | Command family registry and version-aware renderer |
| `atl/knowledge/structured/` | 18 YAML troubleshooting entries + loader/matcher |
| `atl/knowledge/unstructured/` | Stub interfaces for future pgvector integration |
| `atl/state/` | Session state, evidence tracking, contradiction detection |
| `atl/reasoning/` | Preranker, evidence gap analyzer, LLM synthesizer, output validator |
| `atl/policy/` | Guardrail layer: blocked patterns, safety classification, schema enforcement |
| `atl/eval/` | Benchmark runner, scorer, reporter |
| `atl/llm/` | Anthropic provider, redaction middleware, rate limiter |
| `atl/api/` | FastAPI routers for all endpoints |
| `atl/models/` | SQLAlchemy ORM models |
| `atl/schemas/` | Pydantic v2 API schemas |

## Database Schema

- **sessions** — session metadata, triage context
- **turns** — individual command-output pairs
- **signals** — extracted signals per turn
- **hypothesis_snapshots** — analysis state after each turn
- **feedback** — recommendation and session-level feedback
- **knowledge_chunks** — unstructured knowledge (pgvector, future)
