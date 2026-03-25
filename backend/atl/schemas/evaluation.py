import uuid
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel


class EvalCaseResult(BaseModel):
    """Result for a single benchmark case."""

    case_id: str
    session_id: Optional[uuid.UUID] = None
    passed: bool
    score: float  # 0.0 – 1.0
    expected_root_cause: Optional[str] = None
    predicted_root_cause: Optional[str] = None
    top1_correct: bool = False
    top3_correct: bool = False
    turns_to_diagnosis: Optional[int] = None
    notes: Optional[str] = None
    details: dict[str, Any] = {}


class EvalReport(BaseModel):
    """Aggregated evaluation report for a benchmark run."""

    id: uuid.UUID
    benchmark_name: str
    run_at: datetime
    total_cases: int
    passed_cases: int
    failed_cases: int
    accuracy_top1: float
    accuracy_top3: float
    mean_score: float
    mean_turns_to_diagnosis: Optional[float] = None
    case_results: list[EvalCaseResult] = []
    metadata: dict[str, Any] = {}


class EvalRunRequest(BaseModel):
    """Request to start an evaluation benchmark run."""

    benchmark_name: str
    case_ids: Optional[list[str]] = None  # None means run all cases
    dry_run: bool = False
