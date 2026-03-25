'use client'

import { useState } from 'react'
import type { Turn } from '@/lib/types'

interface TurnCardProps {
  turn: Turn
  isActive?: boolean
  onClick?: () => void
}

const statusIcon: Record<string, string> = {
  parsed: '✓',
  partial: '⚠',
  unparsed: '?',
  unsupported: '✗',
}

const statusColor: Record<string, string> = {
  parsed: 'text-green-400',
  partial: 'text-amber-400',
  unparsed: 'text-muted-foreground',
  unsupported: 'text-red-400',
}

export function TurnCard({ turn, isActive, onClick }: TurnCardProps) {
  const [expanded, setExpanded] = useState(false)
  const icon = statusIcon[turn.parser_status] ?? '?'
  const color = statusColor[turn.parser_status] ?? 'text-muted-foreground'

  return (
    <div
      className={`border rounded p-2 mb-1 cursor-pointer transition-colors ${
        isActive ? 'border-primary bg-accent' : 'border-border hover:border-muted-foreground'
      }`}
      onClick={() => { onClick?.(); setExpanded(!expanded) }}
    >
      <div className="flex items-center gap-2 text-sm">
        <span className="text-muted-foreground w-6 text-right">{turn.sequence_number}.</span>
        <span className={`text-xs ${color}`}>[{icon}]</span>
        <span className="text-foreground truncate flex-1 font-mono text-xs">
          {turn.raw_command.slice(0, 60)}{turn.raw_command.length > 60 ? '…' : ''}
        </span>
        {turn.device_role && (
          <span className="text-xs text-muted-foreground">{turn.device_role}</span>
        )}
      </div>
      {expanded && (
        <div className="mt-2 pl-8">
          <div className="text-xs text-muted-foreground mb-1">Command:</div>
          <pre className="text-xs text-foreground bg-muted rounded p-2 overflow-x-auto whitespace-pre-wrap">
            {turn.raw_command}
          </pre>
          <div className="text-xs text-muted-foreground mt-2 mb-1">Output:</div>
          <pre className="text-xs text-muted-foreground bg-muted rounded p-2 overflow-x-auto whitespace-pre-wrap max-h-48">
            {turn.raw_output}
          </pre>
        </div>
      )}
    </div>
  )
}
