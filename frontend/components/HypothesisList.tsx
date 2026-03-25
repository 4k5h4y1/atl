'use client'

import type { Hypothesis } from '@/lib/types'

interface HypothesisListProps {
  hypotheses: Hypothesis[]
}

const confidenceColor: Record<string, string> = {
  high: 'text-green-400 border-green-400',
  medium: 'text-amber-400 border-amber-400',
  low: 'text-muted-foreground border-muted-foreground',
}

export function HypothesisList({ hypotheses }: HypothesisListProps) {
  if (hypotheses.length === 0) {
    return (
      <div className="text-xs text-muted-foreground italic">
        No hypotheses — add more context or run diagnostic commands
      </div>
    )
  }

  return (
    <div className="space-y-2">
      {hypotheses.map((hyp) => (
        <div key={hyp.id} className="border border-border rounded p-2">
          <div className="flex items-center gap-2 mb-1">
            <span className="text-xs text-muted-foreground">#{hyp.rank}</span>
            <span className={`text-xs px-1 border rounded ${confidenceColor[hyp.confidence_band] ?? 'text-muted-foreground border-muted-foreground'}`}>
              {hyp.confidence_band}
            </span>
            <span className="text-sm font-medium text-foreground">{hyp.label}</span>
          </div>
          <div className="flex gap-3 text-xs text-muted-foreground">
            <span className="text-green-400">↑{hyp.supporting_evidence.length}</span>
            <span className="text-red-400">↓{hyp.contradicting_evidence.length}</span>
            <span className="text-amber-400">?{hyp.missing_evidence.length}</span>
          </div>
          {hyp.rationale && (
            <div className="mt-1 text-xs text-muted-foreground italic">
              {hyp.rationale}
            </div>
          )}
        </div>
      ))}
    </div>
  )
}
