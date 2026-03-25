'use client'

import type { HypothesisSnapshot } from '@/lib/types'
import { HypothesisList } from './HypothesisList'
import { NextStepCard } from './NextStepCard'
import { FeedbackButtons } from './FeedbackButtons'
import { EvidenceSummary } from './EvidenceSummary'

interface AnalysisPanelProps {
  snapshot: HypothesisSnapshot | null
  signals: Record<string, { value: string; confidence: string }>
  loading?: boolean
}

export function AnalysisPanel({ snapshot, signals, loading }: AnalysisPanelProps) {
  if (loading) {
    return (
      <div className="h-full flex items-center justify-center text-muted-foreground text-sm">
        Analyzing...
      </div>
    )
  }

  if (!snapshot) {
    return (
      <div className="h-full flex items-center justify-center text-muted-foreground text-sm">
        Step through turns to see analysis
      </div>
    )
  }

  const hypotheses = snapshot.ranked_hypotheses ?? snapshot.hypotheses ?? []
  const hasMissing = hypotheses.some(h => h.missing_evidence.length > 0)
  const allMissing = hypotheses.flatMap(h => h.missing_evidence)
  const uniqueMissing = allMissing.filter((m, i) =>
    allMissing.findIndex(x => x.command_family === m.command_family) === i
  )

  return (
    <div className="h-full overflow-y-auto space-y-4 p-4">
      {/* Evidence */}
      <Section title="Evidence">
        <EvidenceSummary signals={signals} />
      </Section>

      {/* Hypotheses */}
      <Section title="Hypotheses">
        <HypothesisList hypotheses={hypotheses} />
      </Section>

      {/* Contradictions */}
      {snapshot.contradictory_evidence && snapshot.contradictory_evidence.length > 0 && (
        <Section title="Contradictions">
          <div className="text-xs text-red-400">
            {snapshot.contradictory_evidence.map((e, i) => (
              <div key={i}>{e.signal_name} = {e.value} ({e.strength})</div>
            ))}
          </div>
        </Section>
      )}

      {/* Missing Evidence */}
      {hasMissing && (
        <Section title="Missing Evidence">
          <div className="space-y-1">
            {uniqueMissing.slice(0, 5).map((m, i) => (
              <div key={i} className="text-xs">
                <span className={`mr-1 ${m.priority === 'high' ? 'text-red-400' : m.priority === 'medium' ? 'text-amber-400' : 'text-muted-foreground'}`}>
                  [{m.priority}]
                </span>
                <span className="text-foreground">{m.evidence}</span>
                <span className="text-muted-foreground ml-1">via {m.command_family}</span>
              </div>
            ))}
          </div>
        </Section>
      )}

      {/* Next Step */}
      <Section title="Next Step">
        <NextStepCard
          nextStep={snapshot.recommended_next_step}
          degraded={snapshot._degraded}
          degradedReason={snapshot._degraded_reason}
        />
      </Section>

      {/* Feedback */}
      <Section title="Feedback">
        <FeedbackButtons snapshotId={snapshot.id} />
      </Section>

      {/* Decision Tree Position */}
      {snapshot.decision_tree_position && (
        <div className="text-xs text-muted-foreground">
          Decision tree: {snapshot.decision_tree_position}
        </div>
      )}

      {/* Reasoning Trace (collapsible) */}
      {snapshot.reasoning_trace && (
        <details className="text-xs text-muted-foreground">
          <summary className="cursor-pointer hover:text-foreground">Reasoning trace</summary>
          <div className="mt-1 bg-muted rounded p-2">{snapshot.reasoning_trace}</div>
        </details>
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-xs font-bold uppercase text-muted-foreground mb-2 flex items-center gap-2">
        <span>── {title} ──</span>
      </div>
      {children}
    </div>
  )
}
