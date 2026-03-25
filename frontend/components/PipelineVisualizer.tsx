'use client'

import { useCallback, useEffect, useState } from 'react'
import { api } from '@/lib/api'
import type { ModuleInfo, PipelineRunResult } from '@/lib/types'

const CATEGORY_COLORS: Record<string, { border: string; badge: string; text: string }> = {
  ingestion:    { border: '#3B82F6', badge: 'bg-blue-900/60',   text: 'text-blue-400'   },
  parsing:      { border: '#8B5CF6', badge: 'bg-purple-900/60', text: 'text-purple-400' },
  intelligence: { border: '#F97316', badge: 'bg-orange-900/60', text: 'text-orange-400' },
  reasoning:    { border: '#22C55E', badge: 'bg-green-900/60',  text: 'text-green-400'  },
  output:       { border: '#14B8A6', badge: 'bg-teal-900/60',   text: 'text-teal-400'   },
}

const PRESET_LABELS: Record<string, string> = {
  full_pipeline: 'Full Pipeline',
  parse_only: 'Parse Only',
  direct_to_llm: 'Direct to LLM',
}

interface StageTiming {
  status: string
  duration_ms: number
  error: string | null
}

export function PipelineVisualizer() {
  const [modules, setModules] = useState<ModuleInfo[]>([])
  const [loading, setLoading] = useState(true)
  const [toggling, setToggling] = useState<string | null>(null)
  const [applyingPreset, setApplyingPreset] = useState<string | null>(null)
  const [runInput, setRunInput] = useState('')
  const [running, setRunning] = useState(false)
  const [runResult, setRunResult] = useState<PipelineRunResult | null>(null)
  const [runError, setRunError] = useState<string | null>(null)

  const loadModules = useCallback(async () => {
    try {
      const data = await api.modules.list()
      setModules(data)
    } catch (e) {
      console.error('Failed to load modules', e)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void loadModules() }, [loadModules])

  async function handleToggle(moduleId: string, enabled: boolean) {
    setToggling(moduleId)
    try {
      await api.modules.toggle(moduleId, enabled)
      setModules(prev => prev.map(m => m.module_id === moduleId ? { ...m, enabled } : m))
    } catch (e) {
      console.error('Toggle failed', e)
    } finally {
      setToggling(null)
    }
  }

  async function handleApplyPreset(preset: string) {
    setApplyingPreset(preset)
    try {
      await api.modules.applyPreset(preset)
      await loadModules()
    } catch (e) {
      console.error('Preset failed', e)
    } finally {
      setApplyingPreset(null)
    }
  }

  async function handleRun() {
    if (!runInput.trim()) return
    setRunning(true)
    setRunResult(null)
    setRunError(null)
    try {
      const result = await api.modules.run(runInput.trim())
      setRunResult(result)
    } catch (e) {
      setRunError(e instanceof Error ? e.message : 'Run failed')
    } finally {
      setRunning(false)
    }
  }

  const timings = runResult?.stage_timings ?? {}

  if (loading) {
    return (
      <div className="border border-border rounded-lg p-8 text-center text-sm text-muted-foreground">
        Loading pipeline modules…
      </div>
    )
  }

  return (
    <div className="border border-border rounded-lg bg-card/30 overflow-hidden">
      {/* Header + presets */}
      <div className="px-4 py-3 border-b border-border flex items-center justify-between gap-4 flex-wrap">
        <div>
          <div className="text-xs font-bold text-muted-foreground uppercase tracking-wide">
            Pipeline Builder
          </div>
          <div className="text-[10px] text-muted-foreground/60 mt-0.5">
            Toggle stages on/off — disabled stages pass data through unchanged
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-[10px] text-muted-foreground/60 uppercase tracking-wide mr-1">Presets:</span>
          {Object.entries(PRESET_LABELS).map(([key, label]) => (
            <button
              key={key}
              onClick={() => { void handleApplyPreset(key) }}
              disabled={applyingPreset !== null}
              className={`text-xs px-2.5 py-1 border border-border rounded hover:bg-accent transition-colors disabled:opacity-50 ${
                applyingPreset === key ? 'opacity-50' : ''
              }`}
            >
              {applyingPreset === key ? '…' : label}
            </button>
          ))}
        </div>
      </div>

      {/* Module cards — horizontal scroll on small screens */}
      <div className="p-4 overflow-x-auto">
        <div className="flex gap-2 min-w-max items-stretch">
          {modules.map((mod, idx) => {
            const cat = CATEGORY_COLORS[mod.category] ?? CATEGORY_COLORS.ingestion
            const timing = timings[mod.module_id] as StageTiming | undefined
            const isToggling = toggling === mod.module_id
            const isDisabled = !mod.enabled

            return (
              <div key={mod.module_id} className="flex items-center gap-1.5">
                {/* Connector arrow */}
                {idx > 0 && (
                  <div className="text-muted-foreground/30 text-sm select-none">›</div>
                )}

                {/* Module card */}
                <div
                  className={`relative w-[120px] rounded-lg border p-3 flex flex-col gap-2 transition-all ${
                    isDisabled ? 'opacity-40 bg-card/20' : 'bg-card/60'
                  }`}
                  style={{ borderColor: isDisabled ? '#374151' : cat.border }}
                >
                  {/* Category badge */}
                  <div className={`text-[9px] px-1.5 py-0.5 rounded self-start ${cat.badge} ${cat.text} font-medium uppercase tracking-wide`}>
                    {mod.category}
                  </div>

                  {/* Name */}
                  <div className="text-[11px] font-medium leading-tight text-foreground">
                    {mod.display_name}
                  </div>

                  {/* Stage timing indicator (after run) */}
                  {timing && (
                    <div className={`text-[10px] font-log ${
                      timing.status === 'success' ? 'text-green-400' :
                      timing.status === 'error'   ? 'text-red-400'   :
                      timing.status === 'skipped' ? 'text-muted-foreground/50' :
                      'text-muted-foreground'
                    }`}>
                      {timing.status === 'skipped'
                        ? '— skipped'
                        : `${timing.duration_ms}ms`
                      }
                      {timing.error && (
                        <div className="text-red-400/80 text-[9px] truncate mt-0.5" title={timing.error}>
                          {timing.error.slice(0, 30)}…
                        </div>
                      )}
                    </div>
                  )}

                  {/* Toggle switch */}
                  <button
                    onClick={() => { void handleToggle(mod.module_id, !mod.enabled) }}
                    disabled={isToggling || mod.is_required}
                    title={mod.is_required ? 'Required — cannot be disabled' : mod.enabled ? 'Disable' : 'Enable'}
                    className={`mt-auto self-end w-8 h-4 rounded-full transition-colors relative ${
                      mod.enabled ? 'bg-green-600' : 'bg-gray-700'
                    } disabled:opacity-60 disabled:cursor-not-allowed`}
                  >
                    <span
                      className={`absolute top-0.5 w-3 h-3 rounded-full bg-white transition-transform ${
                        mod.enabled ? 'translate-x-4' : 'translate-x-0.5'
                      }`}
                    />
                    {isToggling && (
                      <span className="absolute inset-0 rounded-full animate-pulse bg-white/20" />
                    )}
                  </button>

                  {/* Required lock */}
                  {mod.is_required && (
                    <div className="absolute top-2 right-2 text-[9px] text-muted-foreground/50" title="Required">
                      🔒
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </div>
      </div>

      {/* Legend */}
      <div className="px-4 pb-2 flex items-center gap-3 flex-wrap">
        {Object.entries(CATEGORY_COLORS).map(([cat, colors]) => (
          <div key={cat} className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full" style={{ backgroundColor: colors.border }} />
            <span className="text-[10px] text-muted-foreground/60 capitalize">{cat}</span>
          </div>
        ))}
      </div>

      {/* Run area */}
      <div className="border-t border-border px-4 py-3">
        <div className="flex gap-2 items-end">
          <div className="flex-1">
            <label className="text-[10px] text-muted-foreground/60 uppercase tracking-wide block mb-1">
              Test input — paste a log snippet to run through the active pipeline
            </label>
            <textarea
              value={runInput}
              onChange={e => setRunInput(e.target.value)}
              placeholder="Paste a command output or log snippet here…"
              rows={3}
              className="w-full text-xs bg-background border border-border rounded px-3 py-2 font-log text-foreground focus:outline-none focus:border-[#6C2DC7]/60 resize-none placeholder:text-muted-foreground/40"
            />
          </div>
          <button
            onClick={() => { void handleRun() }}
            disabled={running || !runInput.trim()}
            className="btn-primary text-xs px-4 py-2 disabled:opacity-50 shrink-0 self-end mb-0.5"
          >
            {running ? 'Running…' : 'Run Pipeline'}
          </button>
        </div>

        {/* Run result summary */}
        {runError && (
          <div className="mt-2 text-xs text-red-400 bg-red-950/30 border border-red-800/50 rounded px-3 py-2">
            {runError}
          </div>
        )}

        {runResult && (
          <div className="mt-3 space-y-2">
            <div className="flex items-center gap-3 text-xs">
              <span className="text-muted-foreground">
                Total: <span className="font-log text-foreground">{runResult.total_duration_ms.toFixed(0)}ms</span>
              </span>
              {runResult.is_degraded && (
                <span className="text-amber-400 bg-amber-900/30 border border-amber-800/50 px-2 py-0.5 rounded text-[10px]">
                  ⚠ Degraded — {runResult.degraded_reason ?? 'LLM unavailable'}
                </span>
              )}
            </div>

            {/* Analysis preview */}
            {!!runResult.final_output.analysis && (
              <details className="border border-border rounded">
                <summary className="px-3 py-2 text-xs text-muted-foreground cursor-pointer hover:text-foreground transition-colors">
                  Analysis output ▾
                </summary>
                <pre className="log-block text-[10px] p-3 rounded-b max-h-48 overflow-auto">
                  {JSON.stringify(runResult.final_output.analysis, null, 2)}
                </pre>
              </details>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
