'use client'

import { useState, useEffect, useRef, useCallback } from 'react'
import type { PipelineTrace, DiagnosticsStats } from '@/lib/diagnostics'
import { PIPELINE_STAGES } from '@/lib/diagnostics'
import { getStageEvent } from '@/lib/trace-utils'
import { api } from '@/lib/api'
import { PipelineFlow } from '@/components/diagnostics/PipelineFlow'
import { StageDetail } from '@/components/diagnostics/StageDetail'
import { TraceList } from '@/components/diagnostics/TraceList'
import { StatsBar } from '@/components/diagnostics/StatsBar'
import { InputZone } from '@/components/diagnostics/InputZone'
import { WalkthroughPanel } from '@/components/diagnostics/WalkthroughPanel'
import { useWalkthrough } from '@/hooks/useWalkthrough'
import { PipelineVisualizer } from '@/components/PipelineVisualizer'
import { SelfDiagnostics } from '@/components/SelfDiagnostics'

export default function DiagnosticsPage() {
  const [traces, setTraces] = useState<PipelineTrace[]>([])
  const [selectedTraceId, setSelectedTraceId] = useState<string | null>(null)
  const [selectedStage, setSelectedStage] = useState<string | null>(null)
  const [stats, setStats] = useState<DiagnosticsStats | null>(null)
  const [liveMode, setLiveMode] = useState(false)
  const [loading, setLoading] = useState(true)
  const [activeCount, setActiveCount] = useState(0)
  const eventSourceRef = useRef<EventSource | null>(null)

  // Walkthrough state
  const { state: walkthroughState, runWalkthrough, runFullAnalysis, reset } = useWalkthrough()
  const [walkthroughSessionName, setWalkthroughSessionName] = useState('')
  const [selectedStep, setSelectedStep] = useState(0)
  const [retryOptions, setRetryOptions] = useState<{
    transcriptText: string
    sessionName: string
    productVersion: string
    deploymentMode: string
  } | null>(null)

  const selectedTrace = traces.find(t => t.trace_id === selectedTraceId) ?? null
  const selectedStageObj = selectedStage ? PIPELINE_STAGES.find(s => s.id === selectedStage) ?? null : null
  const selectedEvent = getStageEvent(selectedTrace, selectedStage ?? '')

  const isWalkthroughActive = walkthroughState.status !== 'idle'

  // Load initial diagnostics data
  const loadData = useCallback(async () => {
    try {
      const [tracesData, statsData] = await Promise.all([
        api.diagnostics.traces(50),
        api.diagnostics.stats(),
      ])
      setTraces(tracesData)
      setStats(statsData)
      setActiveCount(tracesData.filter(t => t.overall_status === 'in_progress').length)
      setSelectedTraceId(prev => {
        if (!prev && tracesData.length > 0) return tracesData[0].trace_id
        return prev
      })
    } catch (e) {
      console.error('Failed to load diagnostics', e)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    void loadData()
    const interval = setInterval(() => { void loadData() }, 5000)
    return () => clearInterval(interval)
  }, [loadData])

  // SSE live mode
  useEffect(() => {
    if (!liveMode) {
      eventSourceRef.current?.close()
      eventSourceRef.current = null
      return
    }

    const es = new EventSource('/api/v1/diagnostics/live')
    eventSourceRef.current = es

    es.addEventListener('pipeline_event', (e) => {
      try {
        const event = JSON.parse((e as MessageEvent).data) as { trace_id?: string; stage?: string }
        setTraces(prev => {
          const idx = prev.findIndex(t => t.trace_id === event.trace_id)
          if (idx === -1) {
            void loadData()
            return prev
          }
          const updated = [...prev]
          const trace = { ...updated[idx] }
          trace.events = [...trace.events, event as never]
          if (event.stage) trace.current_stage = event.stage
          updated[idx] = trace
          return updated
        })
      } catch (_) {
        // ignore parse errors
      }
    })

    return () => {
      es.close()
      eventSourceRef.current = null
    }
  }, [liveMode, loadData])

  // --- Walkthrough handlers ---

  function handleRunWalkthrough(opts: {
    transcriptText: string
    sessionName: string
    productVersion: string
    deploymentMode: string
  }) {
    setWalkthroughSessionName(opts.sessionName)
    setSelectedStep(0)
    setRetryOptions(opts)
    void runWalkthrough(opts)
  }

  function handleRunFullAnalysis(opts: {
    transcriptText: string
    sessionName: string
    productVersion: string
    deploymentMode: string
  }) {
    setWalkthroughSessionName(opts.sessionName)
    setSelectedStep(0)
    setRetryOptions(opts)
    void runFullAnalysis(opts)
  }

  function handleStop() {
    reset()
    setSelectedStep(0)
    setRetryOptions(null)
  }

  // "Next Step" from StepDetail — advance manually (already auto-stepping in hook,
  // so this triggers the final analyze when on last step)
  function handleNextStep() {
    if (!walkthroughState.sessionId) return
    if (walkthroughState.currentStep >= walkthroughState.totalSteps) {
      // Run full analysis as final step
      void api.analysis.analyze(walkthroughState.sessionId)
    }
  }

  function handleRetry() {
    if (retryOptions) {
      void runWalkthrough(retryOptions)
    }
  }

  return (
    <main className="min-h-screen bg-background text-foreground">
      {/* Page header */}
      <div className="border-b border-border px-6 py-4">
        <div className="max-w-screen-2xl mx-auto flex items-center justify-between">
          <div>
            <h1 className="text-base font-bold">Pipeline Diagnostics</h1>
            <p className="text-xs text-muted-foreground mt-0.5">
              Step through ATL&apos;s processing pipeline — classify input, extract signals, rank hypotheses, and surface the next command.
            </p>
          </div>
          <div className="flex items-center gap-3">
            <button
              onClick={() => { void loadData() }}
              className="text-xs px-3 py-1.5 border border-border rounded hover:bg-accent"
            >
              Refresh
            </button>
            <label className="flex items-center gap-2 text-xs cursor-pointer">
              <span className="text-muted-foreground">Live Mode</span>
              <button
                onClick={() => setLiveMode(v => !v)}
                className={`relative w-9 h-5 rounded-full transition-colors ${liveMode ? 'bg-blue-600' : 'bg-gray-600'}`}
              >
                <span className={`absolute top-0.5 w-4 h-4 rounded-full bg-white transition-transform ${liveMode ? 'translate-x-4' : 'translate-x-0.5'}`} />
              </button>
              {liveMode && <span className="text-blue-400 animate-pulse">●</span>}
            </label>
          </div>
        </div>
      </div>

      <div className="max-w-screen-2xl mx-auto px-6 py-4 space-y-4">
        {/* Stats bar */}
        {stats && <StatsBar stats={stats} activeCount={activeCount} />}

        {/* System Health */}
        <SelfDiagnostics autoRunQuick={true} />

        {/* Pipeline Builder — module toggles, presets, test runner */}
        <details>
          <summary className="text-xs text-muted-foreground cursor-pointer select-none hover:text-foreground transition-colors py-1 flex items-center gap-1.5">
            <span>Pipeline Builder ▾</span>
            <span className="text-[10px] text-muted-foreground/50">— toggle modules, apply presets, run test input</span>
          </summary>
          <div className="mt-2">
            <PipelineVisualizer />
          </div>
        </details>

        {/* InputZone — always visible */}
        <InputZone
          onRunWalkthrough={handleRunWalkthrough}
          onRunFullAnalysis={handleRunFullAnalysis}
          walkthroughStatus={walkthroughState.status}
        />

        {/* Session error banner with retry */}
        {walkthroughState.status === 'error' && walkthroughState.error && !isWalkthroughActive && (
          <div className="border border-red-800 rounded bg-red-950/30 px-4 py-3 flex items-center justify-between">
            <div>
              <div className="text-sm text-red-400 font-medium">Session error</div>
              <div className="text-xs text-muted-foreground mt-0.5">{walkthroughState.error}</div>
            </div>
            <button
              onClick={handleRetry}
              className="text-xs px-3 py-1.5 border border-red-700 rounded text-red-400 hover:bg-red-900/30 transition-colors"
            >
              Retry
            </button>
          </div>
        )}

        {/* Walkthrough panel — visible when not idle */}
        {isWalkthroughActive && (
          <WalkthroughPanel
            state={walkthroughState}
            sessionName={walkthroughSessionName}
            onStop={handleStop}
            onNextStep={handleNextStep}
            onSelectStep={setSelectedStep}
            selectedStep={selectedStep}
          />
        )}

        {/* Pipeline detail — collapsible, shown always (trace list hidden in walkthrough) */}
        {loading ? (
          <div className="text-sm text-muted-foreground">Loading diagnostics…</div>
        ) : (
          <details open={!isWalkthroughActive}>
            <summary className="text-xs text-muted-foreground cursor-pointer select-none hover:text-foreground transition-colors py-1">
              Show Pipeline Detail ▾
            </summary>

            <div className="mt-3 grid grid-cols-[1fr_220px] gap-4">
              {/* Main content */}
              <div className="space-y-4">
                {/* Pipeline flowchart */}
                <div className="border border-border rounded bg-card/30 p-4">
                  <div className="mb-3">
                    <div className="text-xs font-bold text-muted-foreground uppercase">
                      Pipeline Flow
                      {selectedTrace && (
                        <span className="ml-2 font-normal normal-case text-foreground/60">
                          — trace {selectedTrace.trace_id.slice(0, 8)} · {selectedTrace.trigger} · {selectedTrace.overall_status}
                        </span>
                      )}
                    </div>
                    <div className="text-[10px] text-muted-foreground/60 mt-0.5">
                      Click a stage node to inspect its inputs, outputs, and timing
                    </div>
                  </div>
                  <PipelineFlow
                    trace={selectedTrace}
                    selectedStage={selectedStage}
                    onSelectStage={setSelectedStage}
                  />
                </div>

                {/* Stage detail */}
                <div className="border border-border rounded bg-card min-h-[160px]">
                  <div className="px-4 py-2 border-b border-border">
                    <div className="text-xs font-bold text-muted-foreground uppercase">Stage Detail</div>
                    <div className="text-[10px] text-muted-foreground/60 mt-0.5">
                      Raw inputs consumed and output produced by the selected pipeline stage
                    </div>
                  </div>
                  <StageDetail stage={selectedStageObj} event={selectedEvent} />
                </div>
              </div>

              {/* Trace list sidebar — only when walkthrough is idle */}
              {!isWalkthroughActive && (
                <div className="border border-border rounded bg-card overflow-hidden">
                  <div className="px-3 py-2 border-b border-border text-xs font-bold text-muted-foreground uppercase">
                    Traces ({traces.length})
                  </div>
                  <div className="overflow-y-auto max-h-[600px]">
                    <TraceList
                      traces={traces}
                      selectedTraceId={selectedTraceId}
                      onSelectTrace={setSelectedTraceId}
                    />
                  </div>
                </div>
              )}
            </div>
          </details>
        )}
      </div>
    </main>
  )
}
