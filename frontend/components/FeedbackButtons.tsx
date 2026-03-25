'use client'

import { useState } from 'react'
import { api } from '@/lib/api'

interface FeedbackButtonsProps {
  snapshotId: string
}

export function FeedbackButtons({ snapshotId }: FeedbackButtonsProps) {
  const [submitted, setSubmitted] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const submit = async (type: 'useful' | 'not_useful' | 'wrong' | 'redundant') => {
    try {
      await api.feedback.submit({
        snapshot_id: snapshotId,
        feedback_level: 'recommendation',
        useful: type === 'useful' ? true : type === 'not_useful' ? false : undefined,
        wrong: type === 'wrong' ? true : undefined,
        redundant: type === 'redundant' ? true : undefined,
      })
      setSubmitted(type)
    } catch (_e) {
      setError('Failed to submit feedback')
    }
  }

  if (submitted) {
    return <div className="text-xs text-green-400">Feedback recorded: {submitted}</div>
  }

  return (
    <div className="flex gap-2 flex-wrap">
      {error && <div className="text-xs text-red-400 w-full">{error}</div>}
      <button
        onClick={() => void submit('useful')}
        className="text-xs px-2 py-1 border border-green-400/50 text-green-400 rounded hover:bg-green-400/10 transition-colors"
      >
        👍 Useful
      </button>
      <button
        onClick={() => void submit('not_useful')}
        className="text-xs px-2 py-1 border border-muted text-muted-foreground rounded hover:bg-muted transition-colors"
      >
        👎 Not useful
      </button>
      <button
        onClick={() => void submit('wrong')}
        className="text-xs px-2 py-1 border border-red-400/50 text-red-400 rounded hover:bg-red-400/10 transition-colors"
      >
        ✗ Wrong
      </button>
      <button
        onClick={() => void submit('redundant')}
        className="text-xs px-2 py-1 border border-muted text-muted-foreground rounded hover:bg-muted transition-colors"
      >
        ↩ Redundant
      </button>
    </div>
  )
}
