import type { PipelineTrace, PipelineEvent, StageStatus } from './diagnostics'

export function getStageStatus(trace: PipelineTrace | null, stageId: string): StageStatus {
  if (!trace) return 'pending'
  const events = trace.events.filter(e => e.stage === stageId)
  if (events.length === 0) {
    return 'pending'
  }
  const latestEvent = events[events.length - 1]
  if (latestEvent.status === 'completed') {
    return latestEvent.warnings?.length > 0 ? 'warning' : 'completed'
  }
  if (latestEvent.status === 'failed') return 'failed'
  if (latestEvent.status === 'started') return 'in_progress'
  if (latestEvent.status === 'skipped') return 'skipped'
  return 'pending'
}

export function getStageEvent(trace: PipelineTrace | null, stageId: string): PipelineEvent | null {
  if (!trace) return null
  const events = trace.events.filter(e => e.stage === stageId && e.status !== 'started')
  return events[events.length - 1] ?? null
}

export function formatDuration(ms: number | null | undefined): string {
  if (ms == null) return '—'
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}s`
}

export function formatTraceDuration(trace: PipelineTrace): string {
  if (!trace.completed_at) return 'running…'
  const ms = new Date(trace.completed_at).getTime() - new Date(trace.started_at).getTime()
  return formatDuration(ms)
}
