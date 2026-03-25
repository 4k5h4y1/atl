'use client'

interface EvidenceSummaryProps {
  signals: Record<string, { value: string; confidence: string }>
}

export function EvidenceSummary({ signals }: EvidenceSummaryProps) {
  const entries = Object.entries(signals)
  if (entries.length === 0) {
    return <div className="text-xs text-muted-foreground italic">No signals extracted yet</div>
  }

  // Group by prefix
  const groups: Record<string, Array<[string, { value: string; confidence: string }]>> = {}
  for (const [name, info] of entries) {
    const prefix = name.split('.')[0] ?? name
    if (!groups[prefix]) groups[prefix] = []
    groups[prefix].push([name, info])
  }

  const confidenceColor: Record<string, string> = {
    high: 'text-green-400',
    medium: 'text-amber-400',
    low: 'text-muted-foreground',
  }

  return (
    <div className="space-y-2">
      {Object.entries(groups).map(([prefix, sigs]) => (
        <div key={prefix}>
          <div className="text-xs font-medium text-muted-foreground uppercase mb-1">{prefix}</div>
          {sigs.map(([name, info]) => (
            <div key={name} className="flex justify-between text-xs mb-0.5">
              <span className="text-foreground">{name.split('.').slice(1).join('.')}</span>
              <span className={`${confidenceColor[info.confidence] ?? 'text-muted-foreground'} ml-2`}>
                {String(info.value).slice(0, 30)}
              </span>
            </div>
          ))}
        </div>
      ))}
    </div>
  )
}
