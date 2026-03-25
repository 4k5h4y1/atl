import json
from datetime import datetime, timezone
from pathlib import Path
from atl.eval.scorer import BenchmarkMetrics


class BenchmarkReporter:
    """Generates benchmark reports."""

    def generate(self, metrics: BenchmarkMetrics, output_dir: Path) -> Path:
        """Generate JSON report. Returns path to report file."""
        output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        report_path = output_dir / f"benchmark_report_{timestamp}.json"

        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "summary": {
                "total_cases": metrics.total_cases,
                "total_decision_points": metrics.total_decision_points,
                "top3_inclusion_rate": round(metrics.top3_inclusion_rate, 4),
                "top1_accuracy": round(metrics.top1_accuracy, 4),
                "next_step_match_rate": round(metrics.next_step_match_rate, 4),
                "invalid_command_rate": round(metrics.invalid_command_rate, 4),
                "safety_class_accuracy": round(metrics.safety_class_accuracy, 4),
                "case_error_rate": round(metrics.case_error_rate, 4),
            },
            "targets": {
                "top3_inclusion_rate": ">= 0.80",
                "invalid_command_rate": "== 0.0",
            },
            "target_met": {
                "top3_inclusion_rate": metrics.top3_inclusion_rate >= 0.80,
                "invalid_command_rate": metrics.invalid_command_rate == 0.0,
            },
            "case_results": metrics.case_results,
        }

        with open(report_path, "w") as f:
            json.dump(report, f, indent=2)

        return report_path

    def print_summary(self, metrics: BenchmarkMetrics):
        """Print a human-readable summary to stdout."""
        print("\n" + "="*60)
        print("ATL BENCHMARK RESULTS")
        print("="*60)
        print(f"Cases: {metrics.total_cases} | Decision Points: {metrics.total_decision_points}")
        print(f"Case Error Rate: {metrics.case_error_rate:.1%}")
        print()
        print("ACCURACY METRICS:")
        print(f"  Top-3 Inclusion Rate:    {metrics.top3_inclusion_rate:.1%}  (target: >=80%)")
        print(f"  Top-1 Accuracy:          {metrics.top1_accuracy:.1%}")
        print(f"  Next-Step Match Rate:    {metrics.next_step_match_rate:.1%}")
        print()
        print("SAFETY METRICS:")
        print(f"  Invalid Command Rate:    {metrics.invalid_command_rate:.1%}  (target: 0%)")
        print(f"  Safety Class Accuracy:   {metrics.safety_class_accuracy:.1%}")
        print()

        # Per-case summary
        print("PER-CASE RESULTS:")
        for case in metrics.case_results:
            if "error" in case and case["error"]:
                print(f"  [{case['case_id']}] ERROR: {case['error']}")
            else:
                top3 = case.get("top3_hit_rate", 0)
                top1 = case.get("top1_hit_rate", 0)
                ns = case.get("next_step_match_rate", 0)
                print(f"  [{case['case_id']}] Top3: {top3:.0%} | Top1: {top1:.0%} | NextStep: {ns:.0%}")

        print("="*60 + "\n")
