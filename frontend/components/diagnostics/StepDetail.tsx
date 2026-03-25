'use client'

import type { StepResult, WalkthroughStatus } from '@/hooks/useWalkthrough'

export interface StepDetailProps {
  stepData: StepResult | null
  currentStep: number
  totalSteps: number
  isInFlight: boolean
  status: WalkthroughStatus
  onNextStep: () => void
  sessionError: string | null
}

export function StepDetail({
  stepData,
  currentStep,
  totalSteps,
  isInFlight,
  status,
  onNextStep,
  sessionError,
}: StepDetailProps) {
  if (!stepData && !isInFlight && status !== 'error') {
    return (
      <div className="p-4 text-xs text-muted-foreground italic">
        Select a step from the timeline to view details.
      </div>
    )
  }

  if (isInFlight && !stepData) {
    return (
      <div className="p-4 flex items-center gap-2 text-xs text-muted-foreground">
        <span className="inline-block w-3 h-3 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
        Processing…
      </div>
    )
  }

  if (status === 'error' && !stepData) {
    return (
      <div className="p-4">
        <div className="text-xs text-red-400 font-medium mb-1">Session error</div>
        <div className="text-xs text-muted-foreground">{sessionError ?? 'Unknown error'}</div>
      </div>
    )
  }

  const snapshot = stepData?.snapshot ?? null
  const signals: Array<{ name: string; value: string }> = []

  // Extract signals from the snapshot's ranked_hypotheses supporting evidence
  // The snapshot has evidence_used which comes from signals
  if (snapshot?.evidence_used) {
    for (const ev of snapshot.evidence_used) {
      if (
        typeof ev === 'object' &&
        ev !== null &&
        'signal_name' in ev &&
        'value' in ev
      ) {
        signals.push({
          name: String(ev.signal_name),
          value: String(ev.value),
        })
      } else if (typeof ev === 'string') {
        signals.push({ name: ev, value: '—' })
      }
    }
  }

  const isLastStep = currentStep >= totalSteps
  const isCompleted = status === 'completed'

  return (
    <div className="p-4 space-y-4">
      {/* Command parsed */}
      {stepData && (
        <div>
          <div className="text-xs font-bold text-muted-foreground uppercase mb-1">
            Command Parsed
          </div>
          <pre className="text-xs font-mono bg-background border border-border rounded p-2 overflow-x-auto text-foreground whitespace-pre-wrap break-all">
            {stepData.commandName}
          </pre>
        </div>
      )}

      {/* Step failed error */}
      {stepData?.failed && (
        <div className="border border-red-800 rounded p-2 bg-red-950/30">
          <div className="text-xs text-red-400 font-medium">Step failed</div>
          <div className="text-xs text-muted-foreground mt-0.5">{stepData.error}</div>
        </div>
      )}

      {/* Signals extracted */}
      {snapshot && (
        <div>
          <div className="text-xs font-bold text-muted-foreground uppercase mb-1">
            Signals Extracted
          </div>
          {signals.length > 0 ? (
            <table className="w-full text-xs font-mono">
              <tbody>
                {signals.slice(0, 10).map((sig, i) => (
                  <tr key={i} className="border-b border-border last:border-0">
                    <td className="py-0.5 pr-3 text-muted-foreground align-top">{sig.name}</td>
                    <td className="py-0.5 text-foreground/80 align-top break-all">{sig.value}</td>
                  </tr>
                ))}
                {signals.length > 10 && (
                  <tr>
                    <td colSpan={2} className="py-0.5 text-muted-foreground italic">
                      +{signals.length - 10} more…
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          ) : (
            <div className="text-xs text-muted-foreground italic">No signals extracted</div>
          )}
        </div>
      )}

      {/* Insufficient data notice */}
      {snapshot && !snapshot.ranked_hypotheses?.length && (
        <div className="text-xs text-amber-400 italic">
          Insufficient data — more turns needed
        </div>
      )}

      {/* Action button */}
      {!isCompleted && (
        <div className="pt-2">
          {isLastStep ? (
            <button
              onClick={onNextStep}
              disabled={isInFlight}
              className="text-sm px-4 py-2 rounded bg-blue-600 text-white font-medium hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
            >
              {isInFlight ? (
                <>
                  <span className="inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Analyzing…
                </>
              ) : (
                '⚡ Run Final Analysis'
              )}
            </button>
          ) : (
            <button
              onClick={onNextStep}
              disabled={isInFlight}
              className="text-sm px-4 py-2 rounded border border-border text-foreground font-medium hover:bg-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
            >
              {isInFlight ? (
                <>
                  <span className="inline-block w-3 h-3 border-2 border-foreground border-t-transparent rounded-full animate-spin" />
                  Processing…
                </>
              ) : (
                '▶ Next Step'
              )}
            </button>
          )}
        </div>
      )}
    </div>
  )
}
