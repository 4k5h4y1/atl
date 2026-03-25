'use client'

interface InputZoneProps {
  value: string
  onChange: (v: string) => void
  onSubmit: () => void
  isRunning: boolean
}

const PLACEHOLDER = `Paste iked.elg, vpnd.elg, or any VPN debug log here and watch the pipeline execute in real time…

Example:
[iked0 58028]@r8210fw[14 Feb 12:38:26][ikev2] IKE_SA_INIT failed: NO_PROPOSAL_CHOSEN`

export function InputZone({ value, onChange, onSubmit, isRunning }: InputZoneProps) {
  const hasContent = value.trim().length > 0

  return (
    <div className="space-y-3">
      <textarea
        className="w-full h-40 text-xs font-log bg-[#0A0E14] border border-border rounded p-3
                   text-foreground placeholder:text-muted-foreground/30 resize-none
                   focus:outline-none focus:border-[#EE0C5D]/50 focus:ring-1 focus:ring-[#EE0C5D]/20
                   transition-colors"
        placeholder={PLACEHOLDER}
        value={value}
        onChange={e => onChange(e.target.value)}
        disabled={isRunning}
      />

      <div className="flex items-center gap-3">
        <button
          onClick={onSubmit}
          disabled={!hasContent || isRunning}
          className="btn-primary"
        >
          {isRunning ? (
            <>
              <span className="glass-spinner inline-block">◉</span>
              Running Pipeline…
            </>
          ) : (
            <>▶ Run Glass Watch</>
          )}
        </button>

        {hasContent && !isRunning && (
          <button
            onClick={() => onChange('')}
            className="btn-ghost text-xs"
          >
            Clear
          </button>
        )}

        <span className="text-[10px] text-muted-foreground/40 ml-auto">
          Direct connection to backend — every stage visible in real time
        </span>
      </div>
    </div>
  )
}
