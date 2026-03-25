'use client'

export interface LiveSignal {
  signal_name: string
  signal_value?: string
  value?: string
  confidence?: number | string
  extractor?: string
}

interface SignalStreamProps {
  signals: LiveSignal[]
}

const CONFIDENCE_COLOR: Record<string, string> = {
  high:   'text-green-400',
  medium: 'text-amber-400',
  low:    'text-muted-foreground',
}

export function SignalStream({ signals }: SignalStreamProps) {
  if (signals.length === 0) {
    return (
      <div className="text-xs text-muted-foreground/40 italic px-1 py-2">
        No signals extracted yet
      </div>
    )
  }

  return (
    <div className="space-y-0.5">
      {signals.map((sig, idx) => {
        const val = sig.signal_value ?? sig.value ?? '—'
        const conf = String(sig.confidence ?? '').toLowerCase()
        return (
          <div
            key={`${sig.signal_name}-${idx}`}
            className="glass-signal-row flex items-start gap-2 px-2 py-1.5 rounded hover:bg-muted/20 transition-colors"
            style={{ animationDelay: `${idx * 40}ms` }}
          >
            {/* Dot indicator */}
            <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-[#6C2DC7] shrink-0" />

            {/* Name */}
            <span className="text-[11px] font-log text-[#6C2DC7] shrink-0 min-w-0 truncate max-w-[160px]">
              {sig.signal_name}
            </span>

            {/* Value */}
            <span className="text-[11px] font-log text-foreground/90 flex-1 min-w-0 truncate">
              {val}
            </span>

            {/* Confidence */}
            {conf && (
              <span className={`text-[10px] font-log shrink-0 ${CONFIDENCE_COLOR[conf] ?? 'text-muted-foreground'}`}>
                {conf}
              </span>
            )}
          </div>
        )
      })}
    </div>
  )
}
