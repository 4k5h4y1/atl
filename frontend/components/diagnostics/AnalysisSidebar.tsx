'use client'

import { useState } from 'react'
import type { HypothesisSnapshot, Hypothesis, MissingEvidence, RecommendedNextStep } from '@/lib/types'

export interface AnalysisSidebarProps {
  snapshot: HypothesisSnapshot | null
}

const confidenceBadge: Record<string, string> = {
  high: 'bg-green-900/50 text-green-400 border border-green-700',
  medium: 'bg-yellow-900/50 text-yellow-400 border border-yellow-700',
  low: 'bg-zinc-800 text-zinc-400 border border-zinc-600',
}

const confidenceBarColor: Record<string, string> = {
  high: 'bg-green-500',
  medium: 'bg-yellow-500',
  low: 'bg-zinc-500',
}

const confidenceWidth: Record<string, string> = {
  high: 'w-4/5',
  medium: 'w-1/2',
  low: 'w-1/4',
}

function HypothesisCard({ hyp, index }: { hyp: Hypothesis; index: number }) {
  const [expanded, setExpanded] = useState(false)
  const band = hyp.confidence_band ?? 'low'

  return (
    <div className="border border-border rounded p-2.5 space-y-1.5">
      <div className="flex items-start gap-2">
        <span className="text-xs text-muted-foreground mt-0.5 flex-shrink-0">#{index + 1}</span>
        <div className="flex-1 min-w-0">
          <div className="text-xs font-bold text-foreground leading-tight">{hyp.label}</div>
        </div>
        <span
          className={`text-xs px-1.5 py-0.5 rounded font-mono flex-shrink-0 ${confidenceBadge[band] ?? confidenceBadge.low}`}
        >
          {band.toUpperCase()}
        </span>
      </div>

      {/* Narrow confidence bar */}
      <div className="h-1 bg-border rounded overflow-hidden">
        <div
          className={`h-full rounded transition-all ${confidenceBarColor[band] ?? 'bg-zinc-500'} ${confidenceWidth[band] ?? 'w-1/4'}`}
        />
      </div>

      {/* Rationale */}
      {hyp.rationale && (
        <div className="text-xs text-muted-foreground leading-relaxed line-clamp-2">
          {hyp.rationale}
        </div>
      )}

      {/* Expand evidence */}
      {(hyp.supporting_evidence.length > 0 || hyp.contradicting_evidence.length > 0) && (
        <button
          onClick={() => setExpanded((v) => !v)}
          className="text-xs text-blue-400 hover:text-blue-300 transition-colors"
        >
          {expanded ? '▲ Hide evidence' : '▼ Show evidence'}
        </button>
      )}

      {expanded && (
        <div className="space-y-1 pt-1">
          {hyp.supporting_evidence.map((ev, i) => (
            <div key={i} className="text-xs flex gap-1">
              <span className="text-green-400 flex-shrink-0">↑</span>
              <span className="text-muted-foreground">
                <span className="font-mono text-foreground/70">{ev.signal_name}</span>
                {ev.value ? ` = ${ev.value}` : ''}
              </span>
            </div>
          ))}
          {hyp.contradicting_evidence.map((ev, i) => (
            <div key={i} className="text-xs flex gap-1">
              <span className="text-red-400 flex-shrink-0">↓</span>
              <span className="text-muted-foreground">
                <span className="font-mono text-foreground/70">{ev.signal_name}</span>
                {ev.value ? ` = ${ev.value}` : ''}
              </span>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function MissingEvidenceList({ items }: { items: MissingEvidence[] }) {
  if (items.length === 0) return null
  return (
    <div className="space-y-1">
      <div className="text-xs font-bold text-muted-foreground uppercase">Missing Evidence</div>
      <ul className="space-y-0.5">
        {items.slice(0, 5).map((ev, i) => (
          <li key={i} className="text-xs text-muted-foreground flex gap-1.5">
            <span className="text-amber-400 flex-shrink-0">•</span>
            <span>
              {typeof ev === 'string'
                ? ev
                : `${ev.evidence ?? ''} ${ev.command_family ? `(${ev.command_family})` : ''}`.trim()}
            </span>
          </li>
        ))}
        {items.length > 5 && (
          <li className="text-xs text-muted-foreground italic">+{items.length - 5} more…</li>
        )}
      </ul>
    </div>
  )
}

function NextCommandBlock({ step }: { step: RecommendedNextStep }) {
  const [copied, setCopied] = useState(false)
  const [showWhy, setShowWhy] = useState(false)

  // The RecommendedNextStep type has rendered_command OR command_hint
  const command = step.rendered_command ?? step.command_family ?? ''

  function handleCopy() {
    if (!command) return
    navigator.clipboard.writeText(command).then(() => {
      setCopied(true)
      setTimeout(() => setCopied(false), 2000)
    })
  }

  return (
    <div className="space-y-1.5">
      <div className="text-xs font-bold text-muted-foreground uppercase">
        Next Recommended Command
      </div>
      {command && (
        <pre className="text-xs font-mono bg-background border border-border rounded p-2 overflow-x-auto text-foreground whitespace-pre-wrap break-all">
          {command}
        </pre>
      )}
      {!command && (
        <div className="text-xs text-muted-foreground font-mono">
          {step.command_family}
        </div>
      )}
      <div className="flex gap-2">
        <button
          onClick={handleCopy}
          disabled={!command}
          className="text-xs px-2 py-1 border border-border rounded hover:bg-accent text-muted-foreground hover:text-foreground transition-colors disabled:opacity-40"
        >
          {copied ? '✓ Copied' : 'Copy'}
        </button>
        <button
          onClick={() => setShowWhy((v) => !v)}
          className="text-xs px-2 py-1 border border-border rounded hover:bg-accent text-muted-foreground hover:text-foreground transition-colors"
        >
          {showWhy ? 'Hide Why?' : 'Why?'}
        </button>
      </div>
      {showWhy && (step.why_now ?? (step as unknown as Record<string, string>).rationale) && (
        <div className="text-xs text-muted-foreground bg-background border border-border rounded p-2 leading-relaxed">
          {step.why_now ?? (step as unknown as Record<string, string>).rationale}
        </div>
      )}
    </div>
  )
}

export function AnalysisSidebar({ snapshot }: AnalysisSidebarProps) {
  if (!snapshot) {
    return (
      <div className="p-4 text-xs text-muted-foreground italic">
        Waiting for first analysis…
      </div>
    )
  }

  // ranked_hypotheses is list[Any] from the backend — cast safely
  const hypotheses: Hypothesis[] = Array.isArray(snapshot.ranked_hypotheses)
    ? (snapshot.ranked_hypotheses as Hypothesis[])
    : []

  // Use top 3 hypotheses
  const topHypotheses = hypotheses.slice(0, 3)

  // missing_evidence is list[Any]
  const missingEvidence: MissingEvidence[] = Array.isArray(snapshot.missing_evidence)
    ? (snapshot.missing_evidence as MissingEvidence[])
    : []

  const nextStep = snapshot.recommended_next_step as RecommendedNextStep | null

  return (
    <div className="p-3 space-y-4">
      {/* Hypotheses */}
      <div className="space-y-2">
        <div className="text-xs font-bold text-muted-foreground uppercase">
          Hypotheses
        </div>
        {topHypotheses.length === 0 ? (
          <div className="text-xs text-amber-400 italic">
            Insufficient data — more turns needed
          </div>
        ) : (
          topHypotheses.map((hyp, i) => (
            <HypothesisCard key={hyp.id ?? i} hyp={hyp} index={i} />
          ))
        )}
      </div>

      {/* Missing Evidence */}
      {missingEvidence.length > 0 && (
        <MissingEvidenceList items={missingEvidence} />
      )}

      {/* Next recommended command */}
      {nextStep && <NextCommandBlock step={nextStep} />}

      {/* Degraded notice */}
      {snapshot._degraded && (
        <div className="text-xs text-amber-400 border border-amber-800 rounded p-2 bg-amber-950/20">
          Reasoning engine unavailable — showing raw signals only
          {snapshot._degraded_reason && (
            <div className="mt-0.5 text-muted-foreground">{snapshot._degraded_reason}</div>
          )}
        </div>
      )}
    </div>
  )
}
