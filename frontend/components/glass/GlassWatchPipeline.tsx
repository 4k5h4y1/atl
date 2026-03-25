'use client'

import { useState, useCallback, useRef } from 'react'
import { api } from '@/lib/api'
import { InputZone } from './InputZone'
import { StageList, type StageState } from './StageList'
import { StageDetail } from './StageDetail'
import { SignalStream, type LiveSignal } from './SignalStream'
import { HypothesisRanking, type LiveHypothesis } from './HypothesisRanking'
import { DiagnosisCard, type DiagnosisData } from './DiagnosisCard'

// All 12 pipeline stages in order
const STAGE_DEFS: { id: string; label: string }[] = [
  { id: 'classify',               label: 'Input Classification' },
  { id: 'triage',                 label: 'Triage Field Extraction' },
  { id: 'signals',                label: 'Signal Extraction' },
  { id: 'persist',                label: 'Persistence to DB' },
  { id: 'context',                label: 'Session Context Update' },
  { id: 'decision',               label: 'Analysis Decision' },
  { id: 'contradiction_detection',label: 'Contradiction Detection' },
  { id: 'knowledge_matching',     label: 'Knowledge Matching' },
  { id: 'gap_analysis',           label: 'Evidence Gap Analysis' },
  { id: 'llm_synthesis',          label: 'LLM Synthesis' },
  { id: 'policy_validation',      label: 'Policy Validation' },
  { id: 'questions',              label: 'Question Generation' },
]

function makeInitialStages(): StageState[] {
  return STAGE_DEFS.map(d => ({ id: d.id, label: d.label, status: 'pending' }))
}

function getApiKeyHeader(): Record<string, string> {
  const key = typeof process !== 'undefined'
    ? process.env.NEXT_PUBLIC_ATL_API_KEY ?? ''
    : ''
  return key ? { 'X-ATL-API-Key': key } : {}
}

export function GlassWatchPipeline() {
  const [logText, setLogText] = useState('')
  const [isRunning, setIsRunning] = useState(false)
  const [stages, setStages] = useState<StageState[]>(makeInitialStages())
  const [selectedStage, setSelectedStage] = useState<string | null>(null)
  const [signals, setSignals] = useState<LiveSignal[]>([])
  const [hypotheses, setHypotheses] = useState<LiveHypothesis[]>([])
  const [diagnosis, setDiagnosis] = useState<DiagnosisData | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [totalDurationMs, setTotalDurationMs] = useState<number | null>(null)
  const [rightTab, setRightTab] = useState<'detail' | 'signals' | 'hypotheses' | 'diagnosis'>('detail')
  const abortRef = useRef<AbortController | null>(null)

  const updateStage = useCallback((id: string, patch: Partial<StageState>) => {
    setStages(prev => prev.map(s => s.id === id ? { ...s, ...patch } : s))
  }, [])

  const handleRun = useCallback(async () => {
    if (!logText.trim() || isRunning) return

    // Reset state
    setIsRunning(true)
    setError(null)
    setStages(makeInitialStages())
    setSignals([])
    setHypotheses([])
    setDiagnosis(null)
    setTotalDurationMs(null)
    setSelectedStage(null)

    // Create a session first
    let sid: string
    try {
      const session = await api.sessions.create({
        transcript_text: logText,
        source_type: 'glass_watch',
      })
      sid = session.id
      setSessionId(sid)
    } catch (e) {
      setError(`Failed to create session: ${e instanceof Error ? e.message : String(e)}`)
      setIsRunning(false)
      return
    }

    // Connect directly to backend (bypasses Next.js proxy buffering)
    const url = `http://localhost:8000/api/v1/sessions/${sid}/message/stream`
    const abort = new AbortController()
    abortRef.current = abort

    let currentEvent = ''
    let buffer = ''

    try {
      const resp = await fetch(url, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...getApiKeyHeader(),
        },
        body: JSON.stringify({ content: logText }),
        signal: abort.signal,
      })

      if (!resp.ok) {
        throw new Error(`Backend returned ${resp.status}: ${await resp.text()}`)
      }

      const reader = resp.body!.getReader()
      const decoder = new TextDecoder()

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() ?? ''  // keep incomplete last line

        for (const line of lines) {
          if (line.startsWith('event: ')) {
            currentEvent = line.slice(7).trim()
          } else if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6)) as Record<string, unknown>
              handleSseEvent(currentEvent, data)
            } catch {
              // skip malformed JSON
            }
            currentEvent = ''
          }
        }
      }
    } catch (e) {
      if ((e as Error).name !== 'AbortError') {
        setError(`Stream error: ${e instanceof Error ? e.message : String(e)}`)
      }
    } finally {
      setIsRunning(false)
      abortRef.current = null
    }

    function handleSseEvent(event: string, data: Record<string, unknown>) {
      if (event === 'stage_start') {
        const id = String(data.stage ?? '')
        updateStage(id, {
          status: 'running',
          input_summary: data.input_summary as string | undefined,
          input_preview: data.input_preview as string | undefined,
        })
        setSelectedStage(id)
      } else if (event === 'stage_complete') {
        const id = String(data.stage ?? '')
        updateStage(id, {
          status: (data.status === 'skipped') ? 'skipped' : 'complete',
          duration_ms: typeof data.duration_ms === 'number' ? data.duration_ms : undefined,
          output: (data.output as Record<string, unknown>) ?? {},
          summary: data.summary as string | undefined,
        })
        // Auto-switch right panel tabs based on key stages
        if (id === 'signals') setRightTab('signals')
        if (id === 'knowledge_matching') setRightTab('hypotheses')
        if (id === 'llm_synthesis') setRightTab('diagnosis')
      } else if (event === 'stage_error') {
        const id = String(data.stage ?? '')
        updateStage(id, {
          status: 'error',
          error: String(data.error ?? 'Unknown error'),
          summary: data.summary as string | undefined,
          output: (data.output as Record<string, unknown>) ?? {},
        })
      } else if (event === 'signal_found') {
        setSignals(prev => [...prev, data as unknown as LiveSignal])
      } else if (event === 'pipeline_complete') {
        const ms = data.total_duration_ms
        if (typeof ms === 'number') setTotalDurationMs(ms)

        const resp = data.response as Record<string, unknown> | undefined
        const analysis = resp?.analysis as Record<string, unknown> | undefined

        // Extract hypotheses from multiple possible locations
        const ranked = (
          analysis?.ranked_hypotheses ??
          analysis?.hypotheses ??
          resp?.ranked_hypotheses ??
          resp?.preranked_hypotheses ??
          []
        ) as unknown[]

        if (Array.isArray(ranked) && ranked.length > 0) {
          setHypotheses(ranked.map((h: unknown) => {
            const hyp = h as Record<string, unknown>
            return {
              id: String(hyp.id ?? hyp.entry_id ?? hyp.hypothesis_id ?? ''),
              title: String(hyp.title ?? hyp.label ?? hyp.entry_title ?? hyp.hypothesis_title ?? ''),
              score: Number(hyp.score ?? hyp.total_score ?? 0),
              confidence_band: String(hyp.confidence_band ?? hyp.confidence ?? 'LOW'),
            }
          }))
        } else {
          // Fallback: extract from knowledge_matching stage output if available
          setStages(prev => {
            const kmStage = prev.find(s => s.id === 'knowledge_matching')
            if (kmStage?.output?.top_hypotheses) {
              const stageHyps = kmStage.output.top_hypotheses as Array<Record<string, unknown>>
              if (stageHyps.length > 0) {
                setHypotheses(stageHyps.map((h, i) => ({
                  id: String(h.id ?? i),
                  title: String(h.title ?? h.label ?? '?'),
                  score: Number(h.score ?? 0),
                  confidence_band: String(h.confidence ?? h.confidence_band ?? 'LOW'),
                })))
              }
            }
            return prev
          })
        }

        if (analysis) {
          // Extract rendered_command from recommended_next_step as a command list
          const nextStepObj = analysis.recommended_next_step as Record<string, unknown> | null
          const renderedCmd = nextStepObj?.rendered_command as string | undefined
          const existingCmds = (analysis.recommended_commands ?? analysis.commands_to_run) as string[] | undefined
          const commands = existingCmds ?? (renderedCmd ? [renderedCmd] : undefined)

          setDiagnosis({
            primary_finding: (analysis.primary_finding ?? analysis.reasoning_trace ?? analysis.summary) as string | undefined,
            confidence: analysis.confidence as string | undefined,
            recommended_commands: commands,
            recommended_next_step: analysis.recommended_next_step as DiagnosisData['recommended_next_step'],
            is_degraded: (analysis.is_degraded ?? analysis._degraded) as boolean | undefined,
            degraded_reason: (analysis.degraded_reason ?? analysis._degraded_reason) as string | undefined,
          })
        } else if (resp) {
          setDiagnosis({
            primary_finding: (resp.acknowledgment ?? resp.reasoning_trace) as string | undefined,
            is_degraded: resp.is_degraded as boolean | undefined,
            degraded_reason: resp.degraded_reason as string | undefined,
          })
        }
      }
    }
  }, [logText, isRunning, updateStage])

  const selectedStageObj = stages.find(s => s.id === selectedStage) ?? null
  const completedCount = stages.filter(s => s.status === 'complete' || s.status === 'skipped').length

  return (
    <div className="flex flex-col h-full">
      {/* Input zone */}
      <div className="px-4 py-3 border-b border-border bg-muted/5">
        <InputZone
          value={logText}
          onChange={setLogText}
          onSubmit={() => void handleRun()}
          isRunning={isRunning}
        />
      </div>

      {/* Progress bar */}
      {(isRunning || completedCount > 0) && (
        <div className="h-0.5 bg-muted/30 relative overflow-hidden">
          <div
            className="absolute inset-y-0 left-0 bg-[#EE0C5D] transition-all duration-300"
            style={{ width: `${(completedCount / STAGE_DEFS.length) * 100}%` }}
          />
          {isRunning && (
            <div className="absolute inset-0 glass-data-flow" />
          )}
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="mx-4 mt-3 text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded px-3 py-2">
          {error}
        </div>
      )}

      {/* Main 3-column layout */}
      <div className="flex-1 flex overflow-hidden">
        {/* Left: Stage list */}
        <div className="w-60 shrink-0 border-r border-border overflow-y-auto">
          <div className="flex items-center justify-between px-3 pt-2 pb-1">
            <span className="text-[10px] uppercase font-semibold text-muted-foreground/50 tracking-wider">
              Pipeline Stages
            </span>
            {totalDurationMs !== null && (
              <span className="text-[10px] font-log text-muted-foreground/40">
                {(totalDurationMs / 1000).toFixed(2)}s
              </span>
            )}
          </div>
          <StageList
            stages={stages}
            selectedStage={selectedStage}
            onSelect={setSelectedStage}
          />
          {sessionId && (
            <div className="px-3 pb-3 pt-1">
              <a
                href={`/session/${sessionId}`}
                className="text-[10px] text-[#EE0C5D]/60 hover:text-[#EE0C5D] transition-colors"
              >
                → Open in session chat
              </a>
            </div>
          )}
        </div>

        {/* Center: Stage detail */}
        <div className="w-72 shrink-0 border-r border-border overflow-y-auto">
          <div className="px-3 pt-2 pb-1 text-[10px] uppercase font-semibold text-muted-foreground/50 tracking-wider">
            Stage Output
          </div>
          <StageDetail stage={selectedStageObj} />
        </div>

        {/* Right: Live results */}
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Tab bar */}
          <div className="flex items-center gap-0.5 px-3 pt-2 pb-0 border-b border-border">
            {(['signals', 'hypotheses', 'diagnosis'] as const).map(tab => (
              <button
                key={tab}
                onClick={() => setRightTab(tab)}
                className={`text-[10px] uppercase px-2.5 py-1 rounded-t transition-colors ${
                  rightTab === tab
                    ? 'text-foreground bg-muted/30 border-b-2 border-[#EE0C5D]'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                {tab === 'signals' ? `Signals (${signals.length})` :
                 tab === 'hypotheses' ? `Hypotheses (${hypotheses.length})` :
                 'Diagnosis'}
              </button>
            ))}
          </div>

          {/* Tab content */}
          <div className="flex-1 overflow-y-auto p-3">
            {rightTab === 'signals' && <SignalStream signals={signals} />}
            {rightTab === 'hypotheses' && <HypothesisRanking hypotheses={hypotheses} />}
            {rightTab === 'diagnosis' && <DiagnosisCard diagnosis={diagnosis} />}
          </div>
        </div>
      </div>
    </div>
  )
}
