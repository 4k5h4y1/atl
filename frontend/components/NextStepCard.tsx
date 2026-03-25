'use client'

import type { RecommendedNextStep } from '@/lib/types'

interface NextStepCardProps {
  nextStep: RecommendedNextStep | null
  degraded?: boolean
  degradedReason?: string
}

export function NextStepCard({ nextStep, degraded, degradedReason }: NextStepCardProps) {
  if (degraded || !nextStep) {
    return (
      <div className="border border-amber-400/30 rounded p-3 text-xs text-amber-400">
        {degradedReason
          ? `Analysis incomplete: ${degradedReason}`
          : 'No recommendation available — insufficient evidence or analysis failed'}
      </div>
    )
  }

  const safetyBadge = {
    safe_read_only: { label: 'SAFE', color: 'text-green-400 border-green-400' },
    transient_debug_caution: { label: '⚠ CAUTION', color: 'text-amber-400 border-amber-400' },
    blocked_config_change: { label: '✗ BLOCKED', color: 'text-red-400 border-red-400' },
  }[nextStep.safety_class] ?? { label: 'UNKNOWN', color: 'text-muted-foreground border-muted-foreground' }

  return (
    <div className="border border-border rounded p-3 space-y-2">
      <div className="flex items-center gap-2">
        <span className={`text-xs px-1 border rounded ${safetyBadge.color}`}>
          {safetyBadge.label}
        </span>
        <span className="text-xs text-muted-foreground">{nextStep.command_family}</span>
      </div>
      <pre className="text-xs text-foreground bg-muted rounded p-2 overflow-x-auto whitespace-pre-wrap select-all">
        {nextStep.rendered_command}
      </pre>
      <div className="text-xs text-muted-foreground">
        <span className="font-medium text-foreground">Why: </span>{nextStep.why_now}
      </div>
      {nextStep.expected_discriminator && (
        <div className="text-xs text-muted-foreground">
          <span className="font-medium text-foreground">Discriminates: </span>
          {nextStep.expected_discriminator}
        </div>
      )}
      {nextStep.caution_notes.length > 0 && (
        <div className="text-xs text-amber-400 border border-amber-400/30 rounded p-2">
          {nextStep.caution_notes.map((note, i) => (
            <div key={i}>⚠ {note}</div>
          ))}
        </div>
      )}
    </div>
  )
}
