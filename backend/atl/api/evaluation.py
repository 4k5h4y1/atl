import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from atl.auth import require_api_key

router = APIRouter(
    prefix="/api/v1/eval",
    tags=["evaluation"],
    dependencies=[Depends(require_api_key)],
)

# Directory where JSON reports are persisted
_REPORTS_DIR = Path(__file__).parent.parent.parent / "reports"


@router.post("/run")
async def run_evaluation() -> Any:
    """Run the benchmark evaluation and return summary metrics."""
    from atl.eval.benchmark import BenchmarkLoader, BenchmarkRunner
    from atl.eval.scorer import BenchmarkScorer
    from atl.eval.reporter import BenchmarkReporter

    fixtures_dir = Path(__file__).parent.parent / "eval" / "fixtures"

    loader = BenchmarkLoader()
    cases = loader.load_cases(fixtures_dir)

    runner = BenchmarkRunner()
    results = await runner.run_all(cases)

    scorer = BenchmarkScorer()
    metrics = scorer.score(results)

    reporter = BenchmarkReporter()
    reporter.generate(metrics, _REPORTS_DIR)

    return {
        "total_cases": metrics.total_cases,
        "total_decision_points": metrics.total_decision_points,
        "top3_inclusion_rate": metrics.top3_inclusion_rate,
        "top1_accuracy": metrics.top1_accuracy,
        "next_step_match_rate": metrics.next_step_match_rate,
        "invalid_command_rate": metrics.invalid_command_rate,
        "safety_class_accuracy": metrics.safety_class_accuracy,
        "case_error_rate": metrics.case_error_rate,
        "case_results": metrics.case_results,
    }


@router.get("/reports")
async def list_eval_reports() -> Any:
    """List all evaluation report files in the reports directory."""
    if not _REPORTS_DIR.exists():
        return []

    reports = []
    for report_file in sorted(_REPORTS_DIR.glob("benchmark_report_*.json"), reverse=True):
        try:
            with open(report_file) as f:
                data = json.load(f)
            reports.append({
                "id": report_file.stem,
                "filename": report_file.name,
                "generated_at": data.get("generated_at"),
                "summary": data.get("summary", {}),
                "target_met": data.get("target_met", {}),
            })
        except Exception:
            reports.append({
                "id": report_file.stem,
                "filename": report_file.name,
                "error": "Could not parse report file",
            })

    return reports


@router.get("/reports/{report_id}")
async def get_eval_report(report_id: str) -> Any:
    """Retrieve a specific evaluation report by its stem ID."""
    if not _REPORTS_DIR.exists():
        raise HTTPException(status_code=404, detail="Reports directory not found")

    report_file = _REPORTS_DIR / f"{report_id}.json"
    if not report_file.exists():
        raise HTTPException(status_code=404, detail=f"Report '{report_id}' not found")

    try:
        with open(report_file) as f:
            return json.load(f)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Could not read report: {exc}") from exc
