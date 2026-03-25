"""
Pipeline event system for ATL diagnostics.

Fire-and-forget event emission. Never blocks the pipeline.
Never includes raw content (transcripts, LLM prompts) — only summaries.
"""

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field


class PipelineEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    stage: str
    status: str  # "started" | "completed" | "failed" | "skipped"
    started_at: datetime
    completed_at: Optional[datetime] = None
    duration_ms: Optional[int] = None
    input_summary: dict = Field(default_factory=dict)
    output_summary: dict = Field(default_factory=dict)
    details: dict = Field(default_factory=dict)
    confidence: Optional[str] = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    # Include trace_id for SSE streaming convenience
    trace_id: Optional[str] = None


class PipelineTrace(BaseModel):
    trace_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    session_id: str
    trigger: str  # "session_create" | "analyze" | "step" | "replay" | "message"
    started_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: Optional[datetime] = None
    overall_status: str = "in_progress"  # "in_progress" | "completed" | "failed"
    events: list[PipelineEvent] = Field(default_factory=list)
    current_stage: Optional[str] = None


class PipelineEventBus:
    """
    In-memory event bus for pipeline diagnostics.

    Stores up to MAX_TRACES traces and broadcasts events to SSE subscribers.
    All operations are non-blocking; failures are silently swallowed.
    """

    MAX_TRACES = 100

    def __init__(self) -> None:
        self._traces: dict[str, PipelineTrace] = {}
        self._trace_order: list[str] = []  # insertion order for trimming
        self._subscribers: list[asyncio.Queue] = []
        self._lock = asyncio.Lock()

    def new_trace(self, session_id: str, trigger: str) -> PipelineTrace:
        """Create a new trace and register it."""
        trace = PipelineTrace(session_id=session_id, trigger=trigger)
        self._traces[trace.trace_id] = trace
        self._trace_order.append(trace.trace_id)
        # Trim to MAX_TRACES
        while len(self._trace_order) > self.MAX_TRACES:
            oldest = self._trace_order.pop(0)
            self._traces.pop(oldest, None)
        return trace

    def emit(
        self,
        trace_id: str,
        stage: str,
        status: str,
        input_summary: Optional[dict] = None,
        output_summary: Optional[dict] = None,
        details: Optional[dict] = None,
        confidence: Optional[str] = None,
        warnings: Optional[list[str]] = None,
        errors: Optional[list[str]] = None,
    ) -> Optional[PipelineEvent]:
        """Create an event, append to trace, and broadcast. Returns the event or None on error."""
        try:
            trace = self._traces.get(trace_id)
            if trace is None:
                return None

            now = datetime.now(timezone.utc)
            event = PipelineEvent(
                session_id=trace.session_id,
                stage=stage,
                status=status,
                started_at=now,
                completed_at=now if status != "started" else None,
                input_summary=input_summary or {},
                output_summary=output_summary or {},
                details=details or {},
                confidence=confidence,
                warnings=warnings or [],
                errors=errors or [],
                trace_id=trace_id,
            )

            trace.events.append(event)
            if status == "started":
                trace.current_stage = stage

            # Broadcast non-blocking — only if an event loop is running
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._broadcast(event))
            except RuntimeError:
                pass  # no running event loop (e.g., in tests) — skip broadcast

            return event
        except Exception:  # noqa: BLE001
            return None

    def start_stage(
        self,
        trace_id: str,
        stage: str,
        input_summary: Optional[dict] = None,
    ) -> None:
        """Emit a 'started' event for a stage."""
        try:
            self.emit(
                trace_id=trace_id,
                stage=stage,
                status="started",
                input_summary=input_summary or {},
            )
        except Exception:  # noqa: BLE001
            pass

    def complete_stage(
        self,
        trace_id: str,
        stage: str,
        output_summary: Optional[dict] = None,
        details: Optional[dict] = None,
        confidence: Optional[str] = None,
        warnings: Optional[list[str]] = None,
        errors: Optional[list[str]] = None,
    ) -> None:
        """Emit a 'completed' event, calculating duration from the matching 'started' event."""
        try:
            trace = self._traces.get(trace_id)
            if trace is None:
                return

            now = datetime.now(timezone.utc)

            # Find the matching started event
            started_at = now
            duration_ms = None
            for ev in reversed(trace.events):
                if ev.stage == stage and ev.status == "started":
                    started_at = ev.started_at
                    delta = now - started_at
                    duration_ms = int(delta.total_seconds() * 1000)
                    break

            event = PipelineEvent(
                session_id=trace.session_id,
                stage=stage,
                status="completed",
                started_at=started_at,
                completed_at=now,
                duration_ms=duration_ms,
                output_summary=output_summary or {},
                details=details or {},
                confidence=confidence,
                warnings=warnings or [],
                errors=errors or [],
                trace_id=trace_id,
            )

            trace.events.append(event)
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._broadcast(event))
            except RuntimeError:
                pass
        except Exception:  # noqa: BLE001
            pass

    def fail_stage(
        self,
        trace_id: str,
        stage: str,
        error_message: str,
        details: Optional[dict] = None,
    ) -> None:
        """Emit a 'failed' event for a stage."""
        try:
            trace = self._traces.get(trace_id)
            if trace is None:
                return

            now = datetime.now(timezone.utc)

            started_at = now
            duration_ms = None
            for ev in reversed(trace.events):
                if ev.stage == stage and ev.status == "started":
                    started_at = ev.started_at
                    delta = now - started_at
                    duration_ms = int(delta.total_seconds() * 1000)
                    break

            event = PipelineEvent(
                session_id=trace.session_id,
                stage=stage,
                status="failed",
                started_at=started_at,
                completed_at=now,
                duration_ms=duration_ms,
                details=details or {},
                errors=[error_message],
                trace_id=trace_id,
            )

            trace.events.append(event)
            try:
                loop = asyncio.get_running_loop()
                loop.create_task(self._broadcast(event))
            except RuntimeError:
                pass
        except Exception:  # noqa: BLE001
            pass

    def complete_trace(self, trace_id: str) -> None:
        """Mark a trace as completed."""
        try:
            trace = self._traces.get(trace_id)
            if trace is None:
                return
            trace.completed_at = datetime.now(timezone.utc)
            trace.overall_status = "completed"
        except Exception:  # noqa: BLE001
            pass

    def get_trace(self, trace_id: str) -> Optional[PipelineTrace]:
        return self._traces.get(trace_id)

    def list_traces(self, limit: int = 20) -> list[PipelineTrace]:
        """Return traces newest first."""
        ids = list(reversed(self._trace_order))
        return [self._traces[tid] for tid in ids[:limit] if tid in self._traces]

    def get_session_traces(self, session_id: str) -> list[PipelineTrace]:
        return [
            t for t in reversed([self._traces[tid] for tid in self._trace_order if tid in self._traces])
            if t.session_id == session_id
        ]

    def subscribe(self) -> asyncio.Queue:
        """Return a queue for SSE streaming."""
        q: asyncio.Queue = asyncio.Queue(maxsize=100)
        self._subscribers.append(q)
        return q

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        try:
            self._subscribers.remove(queue)
        except ValueError:
            pass

    async def _broadcast(self, event: PipelineEvent) -> None:
        """Put event on all subscriber queues. Non-blocking — drops if queue is full."""
        for q in list(self._subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                pass
            except Exception:  # noqa: BLE001
                pass


# Module-level singleton
event_bus = PipelineEventBus()
