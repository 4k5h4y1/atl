'use client'

export interface LiveHypothesis {
  id: string
  title: string
  score: number
  confidence_band: string
  max_score?: number
}

interface HypothesisRankingProps {
  hypotheses: LiveHypothesis[]
}

const BAND_COLOR: Record<string, string> = {
  HIGH:   'text-green-400 bg-green-500/10 border-green-500/20',
  MEDIUM: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
  LOW:    'text-muted-foreground bg-muted/20 border-border',
}

const SCORE_BAR_COLOR: Record<string, string> = {
  HIGH:   'bg-green-500',
  MEDIUM: 'bg-amber-500',
  LOW:    'bg-muted-foreground/40',
}

export function HypothesisRanking({ hypotheses }: HypothesisRankingProps) {
  if (hypotheses.length === 0) {
    return (
      <div className="text-xs text-muted-foreground/40 italic px-1 py-2">
        No hypotheses ranked yet
      </div>
    )
  }

  const maxScore = Math.max(...hypotheses.map(h => h.score), 1)

  return (
    <div className="space-y-2">
      {hypotheses.map((h, idx) => {
        const band = h.confidence_band?.toUpperCase() ?? 'LOW'
        const barWidth = Math.round((h.score / maxScore) * 100)
        return (
          <div
            key={h.id}
            className="glass-hypothesis-row rounded border border-border bg-card/60 p-2.5"
            style={{ animationDelay: `${idx * 60}ms` }}
          >
            <div className="flex items-start justify-between gap-2 mb-1.5">
              {/* Rank + title */}
              <div className="flex items-start gap-1.5 min-w-0">
                <span className="text-[10px] font-log text-muted-foreground/50 mt-0.5 shrink-0">
                  #{idx + 1}
                </span>
                <span className="text-xs text-foreground leading-tight">{h.title}</span>
              </div>
              {/* Confidence band badge */}
              <span className={`text-[10px] px-1.5 py-0.5 rounded border font-semibold shrink-0 ${BAND_COLOR[band] ?? BAND_COLOR.LOW}`}>
                {band}
              </span>
            </div>

            {/* Score bar */}
            <div className="flex items-center gap-2">
              <div className="flex-1 h-1 bg-muted/40 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full glass-score-bar ${SCORE_BAR_COLOR[band] ?? SCORE_BAR_COLOR.LOW}`}
                  style={{ width: `${barWidth}%` }}
                />
              </div>
              <span className="text-[10px] font-log text-muted-foreground/60 shrink-0 w-8 text-right">
                {h.score.toFixed(1)}
              </span>
            </div>
          </div>
        )
      })}
    </div>
  )
}
