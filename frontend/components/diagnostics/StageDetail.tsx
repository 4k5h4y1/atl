'use client'
import type { PipelineEvent, PipelineStageDefinition } from '@/lib/diagnostics'
import { formatDuration } from '@/lib/trace-utils'

interface Props {
  stage: PipelineStageDefinition | null
  event: PipelineEvent | null
}

function SummaryTable({ data, title }: { data: Record<string, unknown>; title: string }) {
  const entries = Object.entries(data)
  if (entries.length === 0) return null
  return (
    <div>
      <div className="text-xs font-medium text-muted-foreground uppercase mb-1">{title}</div>
      <div className="border border-border rounded divide-y divide-border">
        {entries.map(([k, v]) => (
          <div key={k} className="flex justify-between px-3 py-1.5 text-xs">
            <span className="text-muted-foreground">{k}</span>
            <span className="text-foreground font-mono">
              {typeof v === 'object' ? JSON.stringify(v) : String(v)}
            </span>
          </div>
        ))}
      </div>
    </div>
  )
}

export function StageDetail({ stage, event }: Props) {
  if (!stage) {
    return (
      <div className="flex items-center justify-center h-32 text-sm text-muted-foreground">
        Select a stage to see details
      </div>
    )
  }

  if (!event) {
    return (
      <div className="p-4 space-y-2">
        <div className="text-sm font-medium">{stage.label}</div>
        <div className="text-sm text-muted-foreground">{stage.description}</div>
        <div className="text-xs text-muted-foreground italic">No data yet — stage not reached</div>
      </div>
    )
  }

  const statusColor = event.status === 'failed' ? 'text-red-400'
    : event.status === 'completed' && event.warnings?.length > 0 ? 'text-yellow-400'
    : event.status === 'completed' ? 'text-green-400'
    : 'text-blue-400'

  return (
    <div className="p-4 space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <div className="text-sm font-medium">{stage.label}</div>
          <div className="text-xs text-muted-foreground">{stage.description}</div>
        </div>
        <div className="text-right">
          <div className={`text-sm font-medium ${statusColor}`}>{event.status}</div>
          <div className="text-xs text-muted-foreground">{formatDuration(event.duration_ms)}</div>
        </div>
      </div>

      <SummaryTable data={event.input_summary || {}} title="Input" />
      <SummaryTable data={event.output_summary || {}} title="Output" />

      {Object.keys(event.details || {}).length > 0 && (
        <SummaryTable data={event.details} title="Details" />
      )}

      {event.warnings?.length > 0 && (
        <div>
          <div className="text-xs font-medium text-yellow-400 uppercase mb-1">Warnings</div>
          {event.warnings.map((w, i) => (
            <div key={i} className="text-xs text-yellow-400 bg-yellow-500/10 rounded px-2 py-1">{w}</div>
          ))}
        </div>
      )}

      {event.errors?.length > 0 && (
        <div>
          <div className="text-xs font-medium text-red-400 uppercase mb-1">Errors</div>
          {event.errors.map((e, i) => (
            <div key={i} className="text-xs text-red-400 bg-red-500/10 rounded px-2 py-1 font-mono">{e}</div>
          ))}
        </div>
      )}

      {event.confidence && (
        <div className="text-xs">
          <span className="text-muted-foreground">Confidence: </span>
          <span className={event.confidence === 'high' ? 'text-green-400' : event.confidence === 'medium' ? 'text-yellow-400' : 'text-red-400'}>
            {event.confidence}
          </span>
        </div>
      )}
    </div>
  )
}
