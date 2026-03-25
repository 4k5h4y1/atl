'use client'

import type { StepResult } from '@/hooks/useWalkthrough'

export interface StepTimelineProps {
  steps: StepResult[]
  currentStep: number
  totalSteps: number
  selectedStep: number
  onSelectStep: (stepNumber: number) => void
}

export function StepTimeline({
  steps,
  currentStep,
  totalSteps,
  selectedStep,
  onSelectStep,
}: StepTimelineProps) {
  if (totalSteps === 0 && steps.length === 0) {
    return (
      <div className="p-3 text-xs text-muted-foreground italic">
        Preparing steps…
      </div>
    )
  }

  // Build a display list: completed/failed steps + in-progress + pending
  const displayCount = Math.max(totalSteps, steps.length)

  return (
    <div className="p-2 space-y-1">
      <div className="px-1 pb-1 text-xs font-bold text-muted-foreground uppercase tracking-wide">
        Steps
      </div>
      {Array.from({ length: displayCount }, (_, i) => {
        const stepNum = i + 1
        const step = steps.find((s) => s.stepNumber === stepNum)
        const isCompleted = step != null && !step.failed
        const isFailed = step != null && step.failed
        const isInProgress = stepNum === currentStep && step == null
        const isSelected = stepNum === selectedStep
        const isClickable = isCompleted || isFailed

        let icon: string
        let iconClass: string
        if (isFailed) {
          icon = '✗'
          iconClass = 'text-red-400'
        } else if (isCompleted) {
          icon = '✓'
          iconClass = 'text-green-400'
        } else if (isInProgress) {
          icon = '●'
          iconClass = 'text-blue-400 animate-pulse'
        } else {
          icon = '○'
          iconClass = 'text-muted-foreground'
        }

        const commandName = step?.commandName ?? (isInProgress ? 'processing…' : '')
        const truncated =
          commandName.length > 22 ? commandName.slice(0, 20) + '…' : commandName

        return (
          <button
            key={stepNum}
            onClick={() => isClickable && onSelectStep(stepNum)}
            disabled={!isClickable}
            className={[
              'w-full text-left px-2 py-1.5 rounded flex items-start gap-2 transition-colors',
              isSelected ? 'bg-accent' : 'hover:bg-accent/50',
              isClickable ? 'cursor-pointer' : 'cursor-default',
            ].join(' ')}
          >
            <span className={`text-xs font-mono mt-0.5 flex-shrink-0 ${iconClass}`}>
              {icon}
            </span>
            <div className="flex-1 min-w-0">
              <span className="text-xs text-muted-foreground">{stepNum}.</span>
              {truncated && (
                <span className="text-xs text-foreground/80 ml-1 font-mono truncate block">
                  {truncated}
                </span>
              )}
            </div>
          </button>
        )
      })}
    </div>
  )
}
