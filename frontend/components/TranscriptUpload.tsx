'use client'

import { useState } from 'react'
import { api } from '@/lib/api'
import type { Session } from '@/lib/types'

interface TranscriptUploadProps {
  onSessionCreated: (session: Session) => void
}

export function TranscriptUpload({ onSessionCreated }: TranscriptUploadProps) {
  const [text, setText] = useState('')
  const [caseId, setCaseId] = useState('')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async () => {
    if (!text.trim()) {
      setError('Please paste a transcript')
      return
    }
    setLoading(true)
    setError(null)
    try {
      const session = await api.sessions.create({
        transcript_text: text,
        source_type: 'paste',
        case_id: caseId || undefined,
      })
      onSessionCreated(session)
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to create session')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="border border-border rounded p-4 space-y-3">
      <h2 className="text-sm font-bold">New Session — Paste Transcript</h2>
      <input
        type="text"
        placeholder="Case ID (optional)"
        value={caseId}
        onChange={(e) => setCaseId(e.target.value)}
        className="w-full text-xs bg-muted border border-border rounded p-2 text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-primary"
      />
      <textarea
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder="Paste terminal transcript here..."
        className="w-full h-48 text-xs bg-muted border border-border rounded p-2 text-foreground placeholder:text-muted-foreground focus:outline-none focus:border-primary font-mono resize-none"
      />
      {error && <div className="text-xs text-red-400">{error}</div>}
      <button
        onClick={() => void handleSubmit()}
        disabled={loading}
        className="text-xs px-4 py-2 bg-primary text-primary-foreground rounded hover:opacity-90 disabled:opacity-50 transition-opacity"
      >
        {loading ? 'Processing...' : 'Ingest Transcript →'}
      </button>
    </div>
  )
}
