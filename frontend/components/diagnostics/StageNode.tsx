'use client'
import type { StageStatus, PipelineEvent, PipelineStageDefinition } from '@/lib/diagnostics'
import { formatDuration } from '@/lib/trace-utils'

// Status color utilities
function statusDot(status: StageStatus): string {
  switch (status) {
    case 'completed': return 'bg-green-500'
    case 'warning': return 'bg-yellow-500'
    case 'failed': return 'bg-red-500'
    case 'in_progress': return 'bg-blue-500 animate-pulse'
    case 'skipped': return 'bg-gray-600'
    default: return 'bg-gray-700'
  }
}

function statusBorder(status: StageStatus): string {
  switch (status) {
    case 'completed': return 'border-green-800'
    case 'warning': return 'border-yellow-700'
    case 'failed': return 'border-red-800'
    case 'in_progress': return 'border-blue-600 ring-1 ring-blue-500'
    case 'skipped': return 'border-gray-700'
    default: return 'border-gray-800'
  }
}

interface Props {
  stage: PipelineStageDefinition
  status: StageStatus
  event: PipelineEvent | null
  isSelected: boolean
  onClick: () => void
}

export function StageNode({ stage, status, event, isSelected, onClick }: Props) {
  return (
    <button
      onClick={onClick}
      className={`
        w-full text-left p-3 rounded border transition-all cursor-pointer
        ${statusBorder(status)}
        ${isSelected ? 'bg-accent' : 'bg-card hover:bg-accent/50'}
      `}
    >
      <div className="flex items-center gap-2 mb-1">
        <span className={`w-2 h-2 rounded-full flex-shrink-0 ${statusDot(status)}`} />
        <span className="text-xs font-medium text-foreground truncate">{stage.label}</span>
        {event?.duration_ms != null && (
          <span className="text-xs text-muted-foreground ml-auto flex-shrink-0">
            {formatDuration(event.duration_ms)}
          </span>
        )}
      </div>
      <p className="text-xs text-muted-foreground pl-4">{stage.description}</p>
      {event && (
        <div className="pl-4 mt-1 space-y-0.5">
          {Object.entries(event.output_summary || {}).slice(0, 2).map(([k, v]) => (
            <div key={k} className="text-xs text-muted-foreground">
              <span className="text-foreground/70">{k}:</span> {String(v)}
            </div>
          ))}
        </div>
      )}
      {event != null && (event.errors ?? []).length > 0 && (
        <div className="pl-4 mt-1 text-xs text-red-400">{event.errors[0]}</div>
      )}
    </button>
  )
}
