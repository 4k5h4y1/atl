"""Diagnostics API — pipeline trace visibility and SSE live streaming."""

import asyncio
import json
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from atl.auth import require_api_key
from atl.diagnostics.events import event_bus, PipelineTrace

router = APIRouter(
    prefix="/api/v1/diagnostics",
    tags=["diagnostics"],
    dependencies=[Depends(require_api_key)],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _trace_to_dict(trace: PipelineTrace) -> dict:
    return trace.model_dump(mode="json")


def _compute_stats() -> dict:
    traces = event_bus.list_traces(limit=event_bus.MAX_TRACES)

    total = len(traces)
    completed = sum(1 for t in traces if t.overall_status == "completed")
    failed = sum(1 for t in traces if t.overall_status == "failed")
    success_rate = (completed / total * 100) if total > 0 else 0.0

    # Trace durations
    durations_ms: list[int] = []
    for t in traces:
        if t.completed_at and t.started_at:
            delta = t.completed_at - t.started_at
            durations_ms.append(int(delta.total_seconds() * 1000))

    avg_duration = int(sum(durations_ms) / len(durations_ms)) if durations_ms else 0
    p95_duration = 0
    if durations_ms:
        sorted_d = sorted(durations_ms)
        idx = max(0, int(len(sorted_d) * 0.95) - 1)
        p95_duration = sorted_d[idx]

    # Per-stage stats
    per_stage: dict[str, dict] = {}
    for trace in traces:
        for ev in trace.events:
            if ev.status == "started":
                continue
            stage = ev.stage
            if stage not in per_stage:
                per_stage[stage] = {"durations": [], "failure_count": 0, "skip_count": 0}
            if ev.status == "completed" and ev.duration_ms is not None:
                per_stage[stage]["durations"].append(ev.duration_ms)
            elif ev.status == "failed":
                per_stage[stage]["failure_count"] += 1
            elif ev.status == "skipped":
                per_stage[stage]["skip_count"] += 1

    per_stage_out: dict[str, dict] = {}
    for stage, data in per_stage.items():
        durations = data["durations"]
        per_stage_out[stage] = {
            "avg_ms": int(sum(durations) / len(durations)) if durations else 0,
            "failure_count": data["failure_count"],
            "skip_count": data["skip_count"],
        }

    # Signals per trace average (from signal_extraction output_summary)
    signals_counts: list[int] = []
    for trace in traces:
        for ev in trace.events:
            if ev.stage == "signal_extraction" and ev.status == "completed":
                count = ev.output_summary.get("signals_extracted", 0)
                if isinstance(count, (int, float)):
                    signals_counts.append(int(count))

    signals_avg = (sum(signals_counts) / len(signals_counts)) if signals_counts else 0.0

    # Traces in last hour
    one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
    traces_last_hour = sum(
        1 for t in traces
        if t.started_at.tzinfo is not None and t.started_at >= one_hour_ago
        or (t.started_at.tzinfo is None and t.started_at >= one_hour_ago.replace(tzinfo=None))
    )

    return {
        "total_traces": total,
        "completed_traces": completed,
        "failed_traces": failed,
        "success_rate_pct": round(success_rate, 1),
        "avg_duration_ms": avg_duration,
        "p95_duration_ms": p95_duration,
        "per_stage": per_stage_out,
        "signals_per_trace_avg": round(signals_avg, 1),
        "traces_last_hour": traces_last_hour,
    }


# ---------------------------------------------------------------------------
# SSE
# ---------------------------------------------------------------------------

async def event_generator(queue: asyncio.Queue):
    try:
        yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=30.0)
                yield f"event: pipeline_event\ndata: {event.model_dump_json()}\n\n"
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"
    finally:
        event_bus.unsubscribe(queue)


@router.get("/live")
async def live_events():
    queue = event_bus.subscribe()
    return StreamingResponse(
        event_generator(queue),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Trace endpoints
# ---------------------------------------------------------------------------

@router.get("/traces")
async def list_traces(limit: int = 20) -> list[dict]:
    return [_trace_to_dict(t) for t in event_bus.list_traces(limit=limit)]


@router.get("/traces/{trace_id}")
async def get_trace(trace_id: str) -> dict:
    trace = event_bus.get_trace(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="Trace not found")
    return _trace_to_dict(trace)


@router.get("/sessions/{session_id}/traces")
async def get_session_traces(session_id: str) -> list[dict]:
    return [_trace_to_dict(t) for t in event_bus.get_session_traces(session_id)]


# ---------------------------------------------------------------------------
# Health & Stats
# ---------------------------------------------------------------------------

@router.get("/health")
async def health() -> dict:
    traces = event_bus.list_traces(limit=event_bus.MAX_TRACES)
    total = len(traces)
    active = sum(1 for t in traces if t.overall_status == "in_progress")
    failed = sum(1 for t in traces if t.overall_status == "failed")
    failure_rate = (failed / total * 100) if total > 0 else 0.0

    last_trace_at: Optional[str] = None
    if traces:
        last_trace_at = traces[0].started_at.isoformat()

    # Per-stage summary
    per_stage: dict[str, dict] = {}
    for trace in traces:
        for ev in trace.events:
            if ev.status == "started":
                continue
            stage = ev.stage
            if stage not in per_stage:
                per_stage[stage] = {"durations": [], "failure_count": 0}
            if ev.status == "completed" and ev.duration_ms is not None:
                per_stage[stage]["durations"].append(ev.duration_ms)
            elif ev.status == "failed":
                per_stage[stage]["failure_count"] += 1

    stages_out: dict[str, dict] = {}
    for stage, data in per_stage.items():
        durations = data["durations"]
        stages_out[stage] = {
            "avg_ms": int(sum(durations) / len(durations)) if durations else 0,
            "failure_count": data["failure_count"],
        }

    return {
        "status": "healthy",
        "total_traces": total,
        "active_traces": active,
        "last_trace_at": last_trace_at,
        "failure_rate_pct": round(failure_rate, 1),
        "stages": stages_out,
    }


@router.get("/stats")
async def stats() -> dict:
    return _compute_stats()
