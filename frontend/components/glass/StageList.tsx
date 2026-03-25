'use client'

export type StageStatus = 'pending' | 'running' | 'complete' | 'error' | 'skipped'

export interface StageState {
  id: string
  label: string
  status: StageStatus
  duration_ms?: number
  output?: Record<string, unknown>
  error?: string
  input_summary?: string
  input_preview?: string
  summary?: string
}

interface StageListProps {
  stages: StageState[]
  selectedStage: string | null
  onSelect: (id: string) => void
}

const STATUS_ICON: Record<StageStatus, string> = {
  pending:  '○',
  running:  '◉',
  complete: '✓',
  error:    '✗',
  skipped:  '–',
}

const STATUS_COLOR: Record<StageStatus, string> = {
  pending:  'text-muted-foreground',
  running:  'text-[#EE0C5D]',
  complete: 'text-green-400',
  error:    'text-red-400',
  skipped:  'text-muted-foreground/50',
}

const STATUS_BG: Record<StageStatus, string> = {
  pending:  '',
  running:  'bg-[#EE0C5D]/8 glass-stage-active',
  complete: '',
  error:    'bg-red-500/8',
  skipped:  '',
}

export function StageList({ stages, selectedStage, onSelect }: StageListProps) {
  return (
    <div className="flex flex-col py-2">
      {stages.map((stage, idx) => {
        const isSelected = stage.id === selectedStage

        return (
          <div key={stage.id}>
            {/* Cable connector (between stages) */}
            {idx > 0 && (
              <div className="flex items-center pl-[26px] h-3">
                <div className={`w-px h-full transition-colors duration-300 ${
                  stages[idx - 1].status === 'complete' || stages[idx - 1].status === 'skipped'
                    ? 'bg-green-500/40'
                    : stages[idx - 1].status === 'running'
                      ? 'bg-[#EE0C5D]/60 glass-cable-pulse'
                      : 'bg-border/30'
                }`} />
              </div>
            )}

            <button
              onClick={() => onSelect(stage.id)}
              className={`flex items-center gap-2.5 px-3 py-2 rounded text-left liquid-transition w-full ${
                isSelected
                  ? 'liquid-glass-elevated border-[#EE0C5D]/40'
                  : `liquid-glass border-transparent hover:border-white/10 ${STATUS_BG[stage.status]}`
              }`}
            >
              {/* Step number */}
              <span className="text-[10px] text-muted-foreground/40 w-4 shrink-0 font-log">
                {String(idx + 1).padStart(2, '0')}
              </span>

              {/* Status icon */}
              <span className={`text-sm w-4 shrink-0 ${STATUS_COLOR[stage.status]} ${
                stage.status === 'running' ? 'glass-spinner inline-block' : ''
              }`}>
                {STATUS_ICON[stage.status]}
              </span>

              {/* Stage name */}
              <span className={`text-xs flex-1 ${
                stage.status === 'pending' ? 'text-muted-foreground/60' : 'text-foreground'
              }`}>
                {stage.label}
              </span>

              {/* Duration */}
              {stage.duration_ms !== undefined && (
                <span className="text-[10px] text-muted-foreground/50 font-log shrink-0">
                  {stage.duration_ms < 1
                    ? `${(stage.duration_ms * 1000).toFixed(0)}µs`
                    : stage.duration_ms < 100
                      ? `${stage.duration_ms.toFixed(1)}ms`
                      : `${Math.round(stage.duration_ms)}ms`}
                </span>
              )}
            </button>
          </div>
        )
      })}
    </div>
  )
}
