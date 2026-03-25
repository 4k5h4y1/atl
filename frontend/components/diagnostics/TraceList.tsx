'use client'
import type { PipelineTrace } from '@/lib/diagnostics'
import { formatTraceDuration } from '@/lib/trace-utils'

interface Props {
  traces: PipelineTrace[]
  selectedTraceId: string | null
  onSelectTrace: (traceId: string) => void
}

function statusIcon(status: string) {
  if (status === 'completed') return '✓'
  if (status === 'failed') return '✗'
  return '…'
}

function statusColor(status: string) {
  if (status === 'completed') return 'text-green-400'
  if (status === 'failed') return 'text-red-400'
  return 'text-blue-400'
}

function formatTime(iso: string) {
  const d = new Date(iso)
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function TraceList({ traces, selectedTraceId, onSelectTrace }: Props) {
  if (traces.length === 0) {
    return (
      <div className="text-xs text-muted-foreground italic p-3">
        No pipeline traces yet. Run an analysis to see data here.
      </div>
    )
  }

  return (
    <div className="divide-y divide-border">
      {traces.map(trace => (
        <button
          key={trace.trace_id}
          onClick={() => onSelectTrace(trace.trace_id)}
          className={`w-full text-left px-3 py-2 hover:bg-accent transition-colors ${
            selectedTraceId === trace.trace_id ? 'bg-accent' : ''
          }`}
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-mono text-muted-foreground">
              {trace.trace_id.slice(0, 8)}
            </span>
            <span className={`text-xs font-bold ${statusColor(trace.overall_status)}`}>
              {statusIcon(trace.overall_status)}
            </span>
          </div>
          <div className="flex items-center justify-between mt-0.5">
            <span className="text-xs text-foreground">{trace.trigger}</span>
            <span className="text-xs text-muted-foreground">{formatTraceDuration(trace)}</span>
          </div>
          <div className="text-xs text-muted-foreground mt-0.5">
            {formatTime(trace.started_at)} · {trace.events.length} events
          </div>
        </button>
      ))}
    </div>
  )
}
