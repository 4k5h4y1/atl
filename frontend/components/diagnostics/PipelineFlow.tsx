'use client'
import { PIPELINE_STAGES, type PipelineTrace } from '@/lib/diagnostics'
import { getStageStatus, getStageEvent } from '@/lib/trace-utils'
import { StageNode } from './StageNode'

interface Props {
  trace: PipelineTrace | null
  selectedStage: string | null
  onSelectStage: (stageId: string) => void
}

const GROUPS = [
  { key: 'ingestion', label: 'Ingestion Pipeline', color: 'text-blue-400 border-blue-900' },
  { key: 'extraction', label: 'Signal Extraction', color: 'text-purple-400 border-purple-900' },
  { key: 'reasoning', label: 'Reasoning Pipeline', color: 'text-green-400 border-green-900' },
] as const

export function PipelineFlow({ trace, selectedStage, onSelectStage }: Props) {
  return (
    <div className="flex gap-4 overflow-x-auto pb-2">
      {GROUPS.map((group, gi) => {
        const stages = PIPELINE_STAGES.filter(s => s.group === group.key)
        return (
          <div key={group.key} className="flex gap-2 items-start flex-shrink-0">
            {/* Group column */}
            <div className="border rounded p-3 min-w-[180px] bg-card/50">
              <div className={`text-xs font-bold uppercase mb-3 ${group.color.split(' ')[0]}`}>
                {group.label}
              </div>
              <div className="space-y-2">
                {stages.map((stage, si) => {
                  const status = getStageStatus(trace, stage.id)
                  const event = getStageEvent(trace, stage.id)
                  return (
                    <div key={stage.id}>
                      <StageNode
                        stage={stage}
                        status={status}
                        event={event}
                        isSelected={selectedStage === stage.id}
                        onClick={() => onSelectStage(stage.id)}
                      />
                      {/* Down arrow between stages */}
                      {si < stages.length - 1 && (
                        <div className="flex justify-center py-0.5">
                          <span className="text-muted-foreground text-xs">↓</span>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
            </div>
            {/* Right arrow between groups */}
            {gi < GROUPS.length - 1 && (
              <div className="flex items-center self-center mt-6">
                <span className="text-muted-foreground text-lg">→</span>
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}
