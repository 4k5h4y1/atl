'use client'

import { useState, useEffect, useCallback } from 'react'
import { useSearchParams } from 'next/navigation'
import { api } from '@/lib/api'
import type { Session, Turn, HypothesisSnapshot } from '@/lib/types'
import { SessionHeader } from '@/components/SessionHeader'
import { TranscriptTimeline } from '@/components/TranscriptTimeline'
import { AnalysisPanel } from '@/components/AnalysisPanel'
import { ConversationPanel } from '@/components/ConversationPanel'

type ViewMode = 'replay' | 'chat'

interface PageProps {
  params: { id: string }
}

export default function SessionPage({ params }: PageProps) {
  const searchParams = useSearchParams()
  const [session, setSession] = useState<Session | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [snapshot, setSnapshot] = useState<HypothesisSnapshot | null>(null)
  const [currentTurn, setCurrentTurn] = useState(0)
  const [loading, setLoading] = useState(false)
  const [initialLoading, setInitialLoading] = useState(true)
  // Default to chat mode always (replay is available via tab)
  const [viewMode, setViewMode] = useState<ViewMode>('chat')

  // Accumulated signals from all snapshots
  const [signals, setSignals] = useState<Record<string, { value: string; confidence: string }>>({})

  useEffect(() => {
    Promise.all([
      api.sessions.get(params.id),
      api.turns.list(params.id),
    ])
      .then(([s, t]) => {
        setSession(s)
        setTurns(t)
        // If turns exist, auto-load the latest analysis state
        if (t.length > 0) {
          api.analysis.analyze(params.id)
            .then(snap => {
              setSnapshot(snap)
              setCurrentTurn(t.length)
              const newSignals: Record<string, { value: string; confidence: string }> = {}
              for (const hyp of snap.ranked_hypotheses ?? []) {
                for (const ev of hyp.supporting_evidence ?? []) {
                  if (ev.signal_name) newSignals[ev.signal_name] = { value: ev.value, confidence: 'high' }
                }
              }
              setSignals(newSignals)
            })
            .catch(() => { /* analysis may fail if no signals yet — that's OK */ })
        }
      })
      .catch(console.error)
      .finally(() => setInitialLoading(false))
  }, [params.id])

  const handleStep = useCallback(async () => {
    setLoading(true)
    try {
      const snap = await api.analysis.step(params.id)
      setSnapshot(snap)
      setCurrentTurn(prev => prev + 1)

      const hypotheses = snap.ranked_hypotheses ?? snap.hypotheses ?? []
      const newSignals: Record<string, { value: string; confidence: string }> = {}
      for (const ev of snap.evidence_used ?? []) {
        if (ev.signal_name) {
          newSignals[ev.signal_name] = { value: ev.value, confidence: 'high' }
        }
      }
      for (const hyp of hypotheses) {
        for (const ev of hyp.supporting_evidence ?? []) {
          if (ev.signal_name) {
            newSignals[ev.signal_name] = { value: ev.value, confidence: 'high' }
          }
        }
      }
      setSignals(prev => ({ ...prev, ...newSignals }))
    } catch (e) {
      console.error('Step failed:', e)
    } finally {
      setLoading(false)
    }
  }, [params.id])

  const handleJumpTo = useCallback((seq: number) => {
    setCurrentTurn(seq)
  }, [])

  if (initialLoading) {
    return (
      <div className="flex items-center justify-center h-48 text-muted-foreground">
        Loading session…
      </div>
    )
  }

  if (!session) {
    return (
      <div className="flex items-center justify-center h-48 text-red-400">
        Session not found
      </div>
    )
  }

  return (
    <div className="h-[calc(100vh-3.5rem)] flex flex-col bg-background text-foreground overflow-hidden">
      {/* Session Header */}
      <SessionHeader session={session} />

      {/* View mode toggle */}
      <div className="flex items-center gap-1 px-3 py-1.5 border-b border-border bg-muted/10">
        <button
          onClick={() => setViewMode('replay')}
          className={`text-xs px-3 py-1 rounded transition-colors ${
            viewMode === 'replay'
              ? 'bg-primary text-primary-foreground'
              : 'text-muted-foreground hover:text-foreground hover:bg-muted/40'
          }`}
        >
          Replay View
        </button>
        <button
          onClick={() => setViewMode('chat')}
          className={`text-xs px-3 py-1 rounded transition-colors ${
            viewMode === 'chat'
              ? 'bg-primary text-primary-foreground'
              : 'text-muted-foreground hover:text-foreground hover:bg-muted/40'
          }`}
        >
          Chat / Analyze
        </button>
      </div>

      {/* Main Content */}
      <div className="flex-1 flex overflow-hidden">
        {viewMode === 'replay' ? (
          <>
            {/* Left: Transcript Timeline (40%) */}
            <div className="w-2/5 border-r border-border overflow-hidden flex flex-col">
              <div className="text-xs font-bold uppercase text-muted-foreground px-3 py-2 border-b border-border">
                Transcript Timeline
              </div>
              <div className="flex-1 overflow-hidden">
                <TranscriptTimeline
                  turns={turns}
                  currentTurn={currentTurn}
                  onStep={() => void handleStep()}
                  onJumpTo={handleJumpTo}
                  loading={loading}
                />
              </div>
            </div>

            {/* Right: Analysis Panel (60%) */}
            <div className="w-3/5 overflow-hidden flex flex-col">
              <div className="text-xs font-bold uppercase text-muted-foreground px-3 py-2 border-b border-border">
                Analysis
              </div>
              <div className="flex-1 overflow-hidden">
                <AnalysisPanel
                  snapshot={snapshot}
                  signals={signals}
                  loading={loading}
                />
              </div>
            </div>
          </>
        ) : (
          /* Chat mode: full width conversation panel */
          <div className="flex-1 overflow-hidden flex flex-col">
            <ConversationPanel sessionId={params.id} />
          </div>
        )}
      </div>
    </div>
  )
}
