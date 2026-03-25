'use client'

export interface DiagnosisData {
  primary_finding?: string
  confidence?: string
  recommended_commands?: string[]
  recommended_next_step?: string | {
    action?: string
    rationale?: string
    why_now?: string
    command_family?: string
    rendered_command?: string
    safety_class?: string
    expected_discriminator?: string
    caution_notes?: string[]
  }
  is_degraded?: boolean
  degraded_reason?: string
}

interface DiagnosisCardProps {
  diagnosis: DiagnosisData | null
}

export function DiagnosisCard({ diagnosis }: DiagnosisCardProps) {
  if (!diagnosis) {
    return (
      <div className="text-xs text-muted-foreground/40 italic px-1 py-2">
        LLM diagnosis will appear here
      </div>
    )
  }

  const nextStep = diagnosis.recommended_next_step
  const nextObj = typeof nextStep === 'object' && nextStep ? nextStep : null

  // Extract action/command from multiple possible keys
  const nextAction = typeof nextStep === 'string'
    ? nextStep
    : nextObj?.rendered_command ?? nextObj?.action ?? nextObj?.command_family ?? ''
  const nextWhy = nextObj?.why_now ?? nextObj?.rationale ?? ''
  const nextDiscriminator = nextObj?.expected_discriminator ?? ''
  const nextSafety = nextObj?.safety_class ?? ''
  const cautionNotes = nextObj?.caution_notes ?? []

  // Confidence badge color
  const confColor = diagnosis.confidence === 'high'
    ? 'text-green-400 bg-green-500/10'
    : diagnosis.confidence === 'medium'
      ? 'text-amber-400 bg-amber-500/10'
      : 'text-muted-foreground bg-muted/20'

  const hasContent = diagnosis.primary_finding || nextAction || (diagnosis.recommended_commands && diagnosis.recommended_commands.length > 0)

  if (!hasContent && !diagnosis.is_degraded) {
    return (
      <div className="text-xs text-muted-foreground/40 italic px-1 py-2">
        LLM diagnosis will appear here
      </div>
    )
  }

  return (
    <div className="glass-diagnosis space-y-3">
      {/* Degraded banner */}
      {diagnosis.is_degraded && (
        <div className="text-xs text-amber-400 bg-amber-500/10 border border-amber-500/30 rounded px-3 py-2">
          LLM synthesis degraded — showing deterministic analysis.
          {diagnosis.degraded_reason && (
            <span className="text-amber-300/70 ml-1">{diagnosis.degraded_reason}</span>
          )}
        </div>
      )}

      {/* Primary finding */}
      {diagnosis.primary_finding && (
        <div>
          <div className="flex items-center gap-2 mb-1.5">
            <span className="text-[10px] uppercase text-muted-foreground/50 font-semibold tracking-wider">
              Primary Finding
            </span>
            {diagnosis.confidence && (
              <span className={`text-[9px] px-1.5 py-0.5 rounded font-bold ${confColor}`}>
                {diagnosis.confidence.toUpperCase()}
              </span>
            )}
          </div>
          <div className="text-sm text-foreground leading-relaxed bg-muted/20 rounded p-2.5 border border-border/50">
            {diagnosis.primary_finding}
          </div>
        </div>
      )}

      {/* Next step */}
      {nextAction && (
        <div>
          <div className="text-[10px] uppercase text-muted-foreground/50 font-semibold mb-1.5 tracking-wider">
            Recommended Next Step
          </div>
          <div className="bg-[#EE0C5D]/5 border border-[#EE0C5D]/20 rounded p-2.5 space-y-1.5">
            <div className="flex items-center gap-2">
              <code className="text-xs text-[#EE0C5D] font-log bg-[#EE0C5D]/10 px-1.5 py-0.5 rounded">
                {nextAction}
              </code>
              {nextSafety && (
                <span className={`text-[9px] px-1.5 py-0.5 rounded ${
                  nextSafety === 'safe_read_only'
                    ? 'text-green-400 bg-green-500/10'
                    : 'text-amber-400 bg-amber-500/10'
                }`}>
                  {nextSafety === 'safe_read_only' ? 'safe' : 'caution'}
                </span>
              )}
            </div>
            {nextWhy && (
              <div className="text-[11px] text-muted-foreground leading-relaxed">{nextWhy}</div>
            )}
            {nextDiscriminator && (
              <div className="text-[11px] text-foreground/60">
                <span className="text-muted-foreground/40">Will confirm/rule out: </span>
                {nextDiscriminator}
              </div>
            )}
            {cautionNotes.length > 0 && (
              <div className="text-[10px] text-amber-400/70 mt-1">
                {cautionNotes.join(' ')}
              </div>
            )}
          </div>
        </div>
      )}

      {/* Commands */}
      {diagnosis.recommended_commands && diagnosis.recommended_commands.length > 0 && (
        <div>
          <div className="text-[10px] uppercase text-muted-foreground/50 font-semibold mb-1 tracking-wider">
            Commands to Run
          </div>
          <div className="space-y-1">
            {diagnosis.recommended_commands.map((cmd, i) => (
              <div key={i} className="log-block text-[11px] py-1.5">
                {cmd}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
