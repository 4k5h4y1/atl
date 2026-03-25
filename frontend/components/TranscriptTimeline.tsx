'use client'

import type { Turn } from '@/lib/types'
import { TurnCard } from './TurnCard'

interface TranscriptTimelineProps {
  turns: Turn[]
  currentTurn: number
  onStep: () => void
  onJumpTo: (seq: number) => void
  loading?: boolean
}

export function TranscriptTimeline({
  turns,
  currentTurn,
  onStep,
  onJumpTo,
  loading,
}: TranscriptTimelineProps) {
  return (
    <div className="h-full flex flex-col">
      <div className="flex-1 overflow-y-auto p-2">
        {turns.length === 0 && (
          <div className="text-xs text-muted-foreground italic p-2">No turns yet</div>
        )}
        {turns.map((turn) => (
          <TurnCard
            key={turn.id}
            turn={turn}
            isActive={turn.sequence_number === currentTurn}
            onClick={() => onJumpTo(turn.sequence_number)}
          />
        ))}
        {currentTurn < turns.length && (
          <div className="text-xs text-muted-foreground text-center mt-2 animate-pulse">
            ► CURRENT ◄
          </div>
        )}
      </div>
      <div className="border-t border-border p-2">
        <button
          onClick={onStep}
          disabled={loading === true || currentTurn >= turns.length}
          className="w-full text-sm px-4 py-2 bg-primary text-primary-foreground rounded hover:opacity-90 disabled:opacity-40 transition-opacity"
        >
          {loading ? 'Analyzing...' : `Step Forward → (${currentTurn}/${turns.length})`}
        </button>
      </div>
    </div>
  )
}
