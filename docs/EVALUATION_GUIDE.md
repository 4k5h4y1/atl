# Evaluation Guide

## Running the benchmark

```bash
# From the atl/ root
make eval

# Or directly
cd backend
python -m atl.eval.benchmark --cases atl/eval/fixtures/ --output reports/
```

## Metrics explained

| Metric | Description | Target |
|---|---|---|
| `top3_inclusion_rate` | % of decision points where the true issue class appears in the top 3 ranked hypotheses | ≥ 80% |
| `top1_accuracy` | % of decision points where the true issue class is ranked #1 | maximize |
| `next_step_match_rate` | % where the recommended command family matches the gold expert path | maximize |
| `invalid_command_rate` | % of recommendations that fail policy validation | **0%** |
| `safety_class_accuracy` | % of commands correctly classified by safety class | 100% |
| `case_error_rate` | % of cases that errored out during evaluation | 0% |

## Adding a benchmark case

1. Create `atl/eval/fixtures/bench_NNN_transcript.txt` — the raw terminal transcript
2. Create `atl/eval/fixtures/bench_NNN_labels.yaml`:

```yaml
case_id: "bench_003"
title: "Brief description"
product_version: "R81.10"
deployment_mode: "standalone"
issue_mode: "tunnel_down"
ike_version: "ikev1"
true_issue_class: "ikev1_phase2_pfs_mismatch"
transcript_file: "bench_003_transcript.txt"

decision_points:
  - after_turn: 3
    expected_top3_hypotheses:
      - "ikev1_phase2_pfs_mismatch"
      - "ikev1_phase2_proposal_mismatch"
    expected_next_step_family: "inspect_phase2_state"
    gold_next_step_family: "inspect_phase2_state"
    notes: "After Phase 1 SA confirmed, Phase 2 failure visible"
```

3. Run `make eval` and check that `top3_inclusion_rate` ≥ 80% for the new case.

## Interpreting results

If `top3_inclusion_rate` is low for a case:
- Check which signals are being extracted at the decision point turn
- Add or improve parsers for the commands in that transcript
- Review the preconditions in the YAML entry — are they too restrictive?

If `next_step_match_rate` is low:
- Check `missing_evidence_targets` in the relevant YAML entries
- The highest-priority, most-discriminating gap should match the gold next step

If `invalid_command_rate` > 0:
- This is a critical failure. Review the policy layer.
- Check `atl/policy/blocked_patterns.py` and `atl/commands/registry.py`
