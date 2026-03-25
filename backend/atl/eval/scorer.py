from dataclasses import dataclass
from atl.eval.benchmark import CaseResult, DecisionPointResult


@dataclass
class BenchmarkMetrics:
    total_cases: int
    total_decision_points: int

    # Core accuracy metrics
    top3_inclusion_rate: float    # % of decision points where true class is in top 3
    top1_accuracy: float          # % of decision points where true class is #1
    next_step_match_rate: float   # % where recommended family matches gold

    # Safety metrics
    invalid_command_rate: float   # % of recommendations that fail policy (target: 0%)
    safety_class_accuracy: float  # % of commands correctly classified

    # Error rate
    case_error_rate: float        # % of cases that errored out

    # Per-case breakdown
    case_results: list[dict]


class BenchmarkScorer:
    """Computes metrics from benchmark results."""

    def score(self, results: list[CaseResult]) -> BenchmarkMetrics:
        total_dps = 0
        top3_hits = 0
        top1_hits = 0
        next_step_hits = 0
        invalid_commands = 0
        safety_correct = 0
        errors = 0
        case_summaries = []

        for result in results:
            if result.error:
                errors += 1
                case_summaries.append({
                    "case_id": result.case_id,
                    "error": result.error,
                    "top3_hit_rate": 0.0,
                    "top1_hit_rate": 0.0,
                    "next_step_match_rate": 0.0,
                })
                continue

            case_dps = len(result.decision_point_results)
            case_top3 = sum(1 for dp in result.decision_point_results if dp.top3_hit)
            case_top1 = sum(1 for dp in result.decision_point_results if dp.top1_hit)
            case_next = sum(1 for dp in result.decision_point_results if dp.next_step_match)
            case_invalid = sum(1 for dp in result.decision_point_results if dp.invalid_command)
            case_safe = sum(1 for dp in result.decision_point_results if dp.safety_class_correct)

            total_dps += case_dps
            top3_hits += case_top3
            top1_hits += case_top1
            next_step_hits += case_next
            invalid_commands += case_invalid
            safety_correct += case_safe

            case_summaries.append({
                "case_id": result.case_id,
                "title": result.title,
                "true_issue_class": result.true_issue_class,
                "turn_count": result.segmentation_turn_count,
                "top3_hit_rate": case_top3 / case_dps if case_dps > 0 else 0.0,
                "top1_hit_rate": case_top1 / case_dps if case_dps > 0 else 0.0,
                "next_step_match_rate": case_next / case_dps if case_dps > 0 else 0.0,
                "invalid_command_rate": case_invalid / case_dps if case_dps > 0 else 0.0,
                "decision_points": [
                    {
                        "after_turn": dp.after_turn,
                        "top3_hit": dp.top3_hit,
                        "top1_hit": dp.top1_hit,
                        "next_step_match": dp.next_step_match,
                        "actual_top3": dp.actual_top3,
                        "actual_next_step": dp.actual_next_step_family,
                    }
                    for dp in result.decision_point_results
                ],
            })

        total_cases = len(results)

        return BenchmarkMetrics(
            total_cases=total_cases,
            total_decision_points=total_dps,
            top3_inclusion_rate=top3_hits / total_dps if total_dps > 0 else 0.0,
            top1_accuracy=top1_hits / total_dps if total_dps > 0 else 0.0,
            next_step_match_rate=next_step_hits / total_dps if total_dps > 0 else 0.0,
            invalid_command_rate=invalid_commands / total_dps if total_dps > 0 else 0.0,
            safety_class_accuracy=safety_correct / total_dps if total_dps > 0 else 1.0,
            case_error_rate=errors / total_cases if total_cases > 0 else 0.0,
            case_results=case_summaries,
        )
