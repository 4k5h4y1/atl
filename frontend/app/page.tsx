'use client'

import { useState, useEffect } from 'react'
import { api } from '@/lib/api'
import type { Session } from '@/lib/types'
import { TranscriptUpload } from '@/components/TranscriptUpload'
import { useRouter } from 'next/navigation'

function issueDot(mode?: string | null): string {
  if (!mode) return 'bg-muted-foreground/50'
  const m = mode.toLowerCase()
  if (m.includes('down') || m.includes('fail')) return 'bg-red-400'
  if (m.includes('flap')) return 'bg-amber-400'
  if (m.includes('auth')) return 'bg-orange-400'
  if (m.includes('rekey') || m.includes('phase2') || m.includes('phase_2')) return 'bg-blue-400'
  if (m.includes('phase1') || m.includes('phase_1')) return 'bg-purple-400'
  return 'bg-muted-foreground/50'
}

export default function HomePage() {
  const [sessions, setSessions] = useState<Session[]>([])
  const [loading, setLoading] = useState(true)
  const [activeAction, setActiveAction] = useState<'upload' | null>(null)
  const [startingChat, setStartingChat] = useState(false)
  const router = useRouter()

  useEffect(() => {
    api.sessions.list()
      .then(data => setSessions(data))
      .catch(console.error)
      .finally(() => setLoading(false))
  }, [])

  const handleSessionCreated = (session: Session) => {
    router.push(`/session/${session.id}`)
  }

  const handleStartChat = async () => {
    setStartingChat(true)
    try {
      const session = await api.sessions.create({
        transcript_text: '[chat session — no transcript]',
        source_type: 'chat',
      })
      router.push(`/session/${session.id}?mode=chat`)
    } catch (e) {
      console.error('Failed to start chat session:', e)
    } finally {
      setStartingChat(false)
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      <div className="max-w-4xl mx-auto px-6 py-8">

        {/* Hero */}
        <div className="mb-8">
          <h1 className="text-3xl font-bold mb-2">
            <span style={{ color: '#EE0C5D' }}>AI Tech Lead</span>
          </h1>
          <p className="text-muted-foreground text-base leading-relaxed max-w-xl">
            AI-powered VPN diagnostic copilot for Check Point TAC engineers.
            Paste a log, start a conversation, or step through the analysis pipeline.
          </p>
        </div>

        {/* Action cards */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-8">
          {/* Card 1: Paste / Upload */}
          <button
            onClick={() => setActiveAction(activeAction === 'upload' ? null : 'upload')}
            className="action-card text-left p-4"
          >
            <div className="text-base font-semibold mb-1">Paste a Log</div>
            <div className="text-xs text-muted-foreground leading-relaxed">
              Upload or paste a VPN transcript to start an analysis session.
            </div>
          </button>

          {/* Card 2: Start Chat */}
          <button
            onClick={() => void handleStartChat()}
            disabled={startingChat}
            className="action-card text-left p-4 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <div className="text-base font-semibold mb-1">
              {startingChat ? 'Starting…' : 'Start a Chat'}
            </div>
            <div className="text-xs text-muted-foreground leading-relaxed">
              Open a blank session and describe the issue in plain text or paste command output.
            </div>
          </button>

          {/* Card 3: Diagnostics */}
          <a href="/diagnostics" className="action-card text-left p-4 block">
            <div className="text-base font-semibold mb-1">Pipeline Diagnostics</div>
            <div className="text-xs text-muted-foreground leading-relaxed">
              Step through ATL&apos;s analysis pipeline in real-time and inspect every stage.
            </div>
          </a>
        </div>

        {/* Upload panel — shown inline when active */}
        {activeAction === 'upload' && (
          <div className="mb-8 border border-border rounded-lg p-4 bg-card">
            <TranscriptUpload onSessionCreated={handleSessionCreated} />
          </div>
        )}

        {/* Sessions list */}
        <div>
          <h2 className="text-xs font-bold text-muted-foreground uppercase tracking-wide mb-3">
            Recent Sessions
          </h2>
          {loading ? (
            <div className="text-sm text-muted-foreground">Loading…</div>
          ) : sessions.length === 0 ? (
            <div className="text-sm text-muted-foreground italic">
              No sessions yet — create one using the cards above.
            </div>
          ) : (
            <div className="space-y-2">
              {sessions.map(session => (
                <div
                  key={session.id}
                  onClick={() => router.push(`/session/${session.id}`)}
                  className="border border-border rounded-lg p-3 cursor-pointer
                             hover:border-muted-foreground hover:bg-muted/10 transition-colors"
                >
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className={`w-2 h-2 rounded-full shrink-0 ${issueDot(session.issue_mode)}`} />
                      <span className="text-sm font-medium">
                        {session.case_id ?? session.id.slice(0, 8) + '…'}
                      </span>
                    </div>
                    <div className="text-xs text-muted-foreground">
                      {session.turn_count} turns
                    </div>
                  </div>
                  <div className="flex gap-3 mt-1.5 text-xs text-muted-foreground pl-4">
                    {session.product_version && <span>{session.product_version}</span>}
                    {session.deployment_mode && <span>{session.deployment_mode}</span>}
                    <span>{session.issue_mode ?? 'unknown issue'}</span>
                    {session.peer_ip && <span>peer: {session.peer_ip}</span>}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </main>
  )
}
