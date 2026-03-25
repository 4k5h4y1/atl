'use client'

import { useState } from 'react'
import type { ConversationStateSummary, TriageFieldStatus } from '@/lib/types'

interface ContextStatusBarProps {
  summary: ConversationStateSummary | null
  onQuickAnswer?: (field: string, value: string) => void
}

const FIELD_LABELS: Record<string, string> = {
  product_version: 'Version',
  deployment_mode: 'Mode',
  peer_ip: 'Peer IP',
  issue_mode: 'Issue',
  ike_version: 'IKE',
  was_working_before: 'Was working',
  change_observed: 'Change',
}

const FIELD_ORDER = [
  'issue_mode',
  'peer_ip',
  'was_working_before',
  'product_version',
  'ike_version',
  'deployment_mode',
  'change_observed',
]

function formatValue(field: string, status: TriageFieldStatus): string {
  const v = status.value
  if (v === null || v === undefined) return '[missing]'
  if (typeof v === 'boolean') return v ? 'yes' : 'no'
  // Format issue_mode nicely
  if (field === 'issue_mode') {
    return String(v).replace('_', ' ')
  }
  return String(v)
}

function FieldPill({
  field,
  status,
  onMissingClick,
}: {
  field: string
  status: TriageFieldStatus | undefined
  onMissingClick: (field: string) => void
}) {
  const label = FIELD_LABELS[field] ?? field
  const missing = !status || status.value === null || status.value === undefined

  if (missing) {
    return (
      <button
        onClick={() => onMissingClick(field)}
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs
                   bg-amber-950/40 border border-amber-700/40 text-amber-400
                   hover:bg-amber-900/50 hover:border-amber-600/60 transition-colors"
        title={`Click to provide ${label}`}
      >
        <span className="text-muted-foreground">{label}:</span>
        <span className="font-medium">[missing]</span>
      </button>
    )
  }

  const confColor =
    status.confidence === 'high'
      ? 'text-green-400'
      : status.confidence === 'medium'
      ? 'text-amber-400'
      : 'text-muted-foreground'

  return (
    <span
      className="inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs
                 bg-green-950/30 border border-green-800/30"
      title={`Source: ${status.source} | Confidence: ${status.confidence}`}
    >
      <span className="text-muted-foreground">{label}:</span>
      <span className={`font-medium ${confColor}`}>{formatValue(field, status)}</span>
      <span className="text-green-500 text-[10px]">✓</span>
    </span>
  )
}

export function ContextStatusBar({ summary, onQuickAnswer }: ContextStatusBarProps) {
  const [activeMissingField, setActiveMissingField] = useState<string | null>(null)
  const [inputValue, setInputValue] = useState('')

  if (!summary) {
    return (
      <div className="flex items-center gap-2 px-3 py-1.5 border-b border-border bg-muted/20">
        <span className="text-xs text-muted-foreground">No context yet — paste logs or describe the issue</span>
      </div>
    )
  }

  const handleMissingClick = (field: string) => {
    setActiveMissingField(prev => (prev === field ? null : field))
    setInputValue('')
  }

  const handleSubmitAnswer = () => {
    if (!activeMissingField || !inputValue.trim()) return
    onQuickAnswer?.(activeMissingField, inputValue.trim())
    setActiveMissingField(null)
    setInputValue('')
  }

  const knownCount = summary.triage_fields_known
  const totalRequired = FIELD_ORDER.length
  const pct = Math.round((knownCount / totalRequired) * 100)

  return (
    <div className="border-b border-border bg-muted/10">
      {/* Main status row */}
      <div className="flex items-center gap-2 px-3 py-1.5 flex-wrap">
        {/* Progress indicator */}
        <span className="text-xs text-muted-foreground shrink-0">
          Context {pct}%
        </span>
        <div className="w-16 h-1 bg-muted rounded-full overflow-hidden shrink-0">
          <div
            className="h-full bg-green-500 rounded-full transition-all duration-300"
            style={{ width: `${pct}%` }}
          />
        </div>

        <span className="text-muted-foreground text-xs">|</span>

        {/* Field pills */}
        {FIELD_ORDER.map(field => (
          <FieldPill
            key={field}
            field={field}
            status={summary.known[field]}
            onMissingClick={handleMissingClick}
          />
        ))}
      </div>

      {/* Quick-answer popover (inline) */}
      {activeMissingField && (
        <div className="px-3 pb-2 flex items-center gap-2">
          <span className="text-xs text-muted-foreground">
            {FIELD_LABELS[activeMissingField] ?? activeMissingField}:
          </span>
          <input
            autoFocus
            type="text"
            value={inputValue}
            onChange={e => setInputValue(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter') handleSubmitAnswer()
              if (e.key === 'Escape') setActiveMissingField(null)
            }}
            placeholder={`Enter ${FIELD_LABELS[activeMissingField] ?? activeMissingField}…`}
            className="flex-1 max-w-xs text-xs bg-muted border border-border rounded px-2 py-1
                       text-foreground placeholder:text-muted-foreground focus:outline-none
                       focus:border-primary"
          />
          <button
            onClick={handleSubmitAnswer}
            className="text-xs px-2 py-1 bg-primary text-primary-foreground rounded
                       hover:bg-primary/90 transition-colors"
          >
            OK
          </button>
          <button
            onClick={() => setActiveMissingField(null)}
            className="text-xs px-2 py-1 text-muted-foreground hover:text-foreground transition-colors"
          >
            Cancel
          </button>
        </div>
      )}
    </div>
  )
}
