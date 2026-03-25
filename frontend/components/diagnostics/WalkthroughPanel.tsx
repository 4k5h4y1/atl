'use client'

import type { WalkthroughState } from '@/hooks/useWalkthrough'
import { StepTimeline } from './StepTimeline'
import { StepDetail } from './StepDetail'
import { AnalysisSidebar } from './AnalysisSidebar'

export interface WalkthroughPanelProps {
  state: WalkthroughState
  sessionName: string
  onStop: () => void
  onNextStep: () => void
  onSelectStep: (stepNumber: number) => void
  selectedStep: number
}

export function WalkthroughPanel({
  state,
  sessionName,
  onStop,
  onNextStep,
  onSelectStep,
  selectedStep,
}: WalkthroughPanelProps) {
  const { status, currentStep, totalSteps, steps, latestSnapshot } = state
  const isInFlight = status === 'creating_session' || status === 'stepping'

  const displayStep = selectedStep > 0 ? selectedStep : currentStep
  const stepData = steps.find((s) => s.stepNumber === displayStep) ?? null

  // Determine which snapshot to show in sidebar
  // Use the selected step's snapshot if available, otherwise latest
  const sidebarSnapshot = stepData?.snapshot ?? latestSnapshot

  return (
    <div className="border border-border rounded bg-card overflow-hidden">
      {/* Panel header */}
      <div className="px-4 py-2.5 border-b border-border flex items-center justify-between bg-card/50">
        <div className="flex items-center gap-3">
          <span className="text-xs font-bold text-foreground truncate max-w-[200px]">
            {sessionName || 'Walkthrough'}
          </span>
          <span className="text-xs text-muted-foreground">
            {totalSteps > 0
              ? `Step ${Math.min(currentStep, totalSteps)} of ${totalSteps}`
              : status === 'creating_session'
              ? 'Creating session…'
              : ''}
          </span>
          {status === 'completed' && (
            <span className="text-xs text-green-400 font-medium">✓ Complete</span>
          )}
          {status === 'error' && (
            <span className="text-xs text-red-400 font-medium">✗ Error</span>
          )}
          {isInFlight && (
            <span className="inline-block w-3 h-3 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
          )}
        </div>
        <button
          onClick={onStop}
          className="text-xs px-3 py-1 border border-border rounded hover:bg-accent text-muted-foreground hover:text-foreground transition-colors"
        >
          ← Back to Overview
        </button>
      </div>

      {/* Three-column body */}
      <div
        className="grid gap-0"
        style={{
          gridTemplateColumns: 'clamp(160px, 200px, 220px) 1fr clamp(240px, 280px, 320px)',
        }}
      >
        {/* Left: Step timeline */}
        <div className="border-r border-border overflow-y-auto" style={{ maxHeight: '520px' }}>
          <StepTimeline
            steps={steps}
            currentStep={currentStep}
            totalSteps={totalSteps}
            selectedStep={displayStep}
            onSelectStep={onSelectStep}
          />
        </div>

        {/* Center: Step detail */}
        <div className="border-r border-border overflow-y-auto" style={{ maxHeight: '520px' }}>
          <StepDetail
            stepData={stepData}
            currentStep={displayStep}
            totalSteps={totalSteps}
            isInFlight={isInFlight}
            status={status}
            onNextStep={onNextStep}
            sessionError={status === 'error' ? state.error : null}
          />
        </div>

        {/* Right: Analysis sidebar */}
        <div className="overflow-y-auto" style={{ maxHeight: '520px' }}>
          <AnalysisSidebar snapshot={sidebarSnapshot} />
        </div>
      </div>
    </div>
  )
}
