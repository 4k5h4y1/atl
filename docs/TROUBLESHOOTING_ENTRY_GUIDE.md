# How to Write a Troubleshooting Entry

Each entry in `atl/knowledge/structured/entries/` models one node in the expert diagnostic decision tree.

## File naming
`<issue_id>.yaml` — use the same value as the `id` field. Example: `ikev1_phase1_proposal_mismatch.yaml`

## Required fields

```yaml
id: ikev1_phase1_proposal_mismatch        # unique, snake_case
title: "IKEv1 Phase 1 Proposal Mismatch" # human-readable label
issue_mode: tunnel_down                   # tunnel_down | traffic_failure | intermittent
issue_class: "tunnel_down.ikev1.phase1.proposal_mismatch"  # dot-notation path
applies_to_versions: ["R80.10", "R80.20", "R80.40", "R81", "R81.10", "R81.20", "R82"]
applies_to_deployment_modes: ["standalone", "distributed"]
applies_to_ike_version: "ikev1"           # ikev1 | ikev2 | both | null
decision_tree_position: "§3.3.1/round1"  # reference to decision tree section
preconditions:
  - "issue_mode == tunnel_down"
  - "ike_version == ikev1 OR ike_version == unknown"
```

## Signals

Signal names follow `<category>.<specific>` convention:
- `ike.` — IKE state signals
- `ipsec.` — IPsec/Phase 2 signals
- `debug.` — log/debug-derived signals
- `env.` — environment signals
- `traffic.` — traffic flow signals
- `system.` — resource signals (CPU/memory)
- `enc_domain.` — encryption domain signals

Supporting signals increase the hypothesis score. Contradicting signals decrease it.

Signal strength values: `strong` (3 pts), `moderate` (1.5 pts), `weak` (0.5 pts).

Contradicting signal penalty: strength × 2.

## Confidence bands
- `high`: score ≥ 5.0 AND no contradicting signals
- `medium`: score ≥ 2.0
- `low`: score < 2.0

## Testing your entry
After adding an entry, verify it loads:
```bash
cd backend
python -c "from atl.knowledge.structured.loader import KnowledgeLoader; entries = KnowledgeLoader().load_all(); print(f'{len(entries)} entries loaded')"
```

Then add a benchmark case to `atl/eval/fixtures/` to verify it ranks correctly.
