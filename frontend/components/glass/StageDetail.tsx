'use client'

import { useState } from 'react'
import type { StageState } from './StageList'

interface StageDetailProps {
  stage: StageState | null
}

/* ── Human-readable renderers for known output shapes ────────── */

function renderKeyValue(obj: Record<string, unknown>, depth = 0): JSX.Element {
  const entries = Object.entries(obj).filter(
    ([, v]) => v !== null && v !== undefined && v !== ''
  )
  if (entries.length === 0) return <span className="text-muted-foreground/40 italic">empty</span>

  return (
    <div className={`space-y-1.5 ${depth > 0 ? 'ml-3 pl-3 border-l border-border/30' : ''}`}>
      {entries.map(([key, value]) => (
        <div key={key}>
          <span className="text-[10px] font-log text-[#6C2DC7]/70 uppercase tracking-wider">{key.replace(/_/g, ' ')}</span>
          <div className="mt-0.5">
            {typeof value === 'object' && value !== null && !Array.isArray(value) ? (
              renderKeyValue(value as Record<string, unknown>, depth + 1)
            ) : Array.isArray(value) ? (
              value.length === 0 ? (
                <span className="text-[11px] text-muted-foreground/50 italic">none</span>
              ) : (
                <div className="flex flex-wrap gap-1 mt-0.5">
                  {value.map((item, i) => (
                    <span key={i} className="text-[11px] bg-[#6C2DC7]/10 text-[#6C2DC7] px-1.5 py-0.5 rounded font-log">
                      {typeof item === 'object'
                        ? String((item as Record<string, unknown>).name ?? (item as Record<string, unknown>).title ?? (item as Record<string, unknown>).command ?? JSON.stringify(item))
                        : String(item)}
                    </span>
                  ))}
                </div>
              )
            ) : typeof value === 'boolean' ? (
              <span className={`text-[11px] font-semibold ${value ? 'text-green-400' : 'text-red-400'}`}>
                {value ? '✓ yes' : '✗ no'}
              </span>
            ) : typeof value === 'number' ? (
              <span className="text-[11px] font-log text-foreground">{value}</span>
            ) : (
              <span className="text-[11px] text-foreground/90">{String(value)}</span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

function renderHypothesesTable(hypotheses: Array<Record<string, unknown>>): JSX.Element {
  if (!hypotheses || hypotheses.length === 0)
    return <span className="text-muted-foreground/40 italic text-[11px]">No candidates</span>

  return (
    <div className="space-y-1.5">
      {hypotheses.map((h, i) => {
        const score = Number(h.score ?? 0)
        const confidence = String(h.confidence ?? h.confidence_band ?? 'LOW').toUpperCase()
        const barColor =
          confidence === 'HIGH' ? 'bg-green-500' :
          confidence === 'MEDIUM' ? 'bg-amber-500' :
          'bg-muted-foreground/40'
        const maxScore = 15
        const barWidth = Math.min(Math.round((score / maxScore) * 100), 100)
        return (
          <div key={String(h.id ?? i)} className="bg-card/40 border border-border/40 rounded p-2">
            <div className="flex items-center justify-between mb-1">
              <span className="text-[11px] text-foreground font-medium">
                <span className="text-muted-foreground/40 mr-1">#{i + 1}</span>
                {String(h.title ?? h.label ?? h.id ?? '?')}
              </span>
              <span className={`text-[9px] px-1.5 py-0.5 rounded font-bold ${
                confidence === 'HIGH' ? 'text-green-400 bg-green-500/10' :
                confidence === 'MEDIUM' ? 'text-amber-400 bg-amber-500/10' :
                'text-muted-foreground bg-muted/20'
              }`}>
                {confidence}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <div className="flex-1 h-1 bg-muted/30 rounded-full overflow-hidden">
                <div className={`h-full rounded-full ${barColor}`} style={{ width: `${barWidth}%` }} />
              </div>
              <span className="text-[10px] font-log text-muted-foreground/60 w-7 text-right">{score}</span>
            </div>
          </div>
        )
      })}
    </div>
  )
}

/* ── Packet-tracer Capture Panel ─────────────────────────────── */

function CapturePanel({
  label,
  accentClass,
  textClass,
  summary,
  data,
  rawPreview,
}: {
  label: string
  accentClass: string   // bg-* class for the accent bar
  textClass: string     // text-* class for label + chevron
  summary?: string
  data?: Record<string, unknown>
  rawPreview?: string
}) {
  const [expanded, setExpanded] = useState(false)

  if (!summary && !data && !rawPreview) return null

  return (
    <div>
      <button
        onClick={() => setExpanded(!expanded)}
        className="flex items-center gap-1.5 mb-1.5 group w-full text-left"
      >
        <div className={`w-1 h-3 ${accentClass} rounded-full`} />
        <span className={`text-[10px] uppercase font-bold ${textClass} tracking-wider`}>
          {label}
        </span>
        <span className="text-[10px] text-muted-foreground/30 ml-auto group-hover:text-muted-foreground/50 transition-colors">
          {expanded ? '▼ collapse' : '▶ expand'}
        </span>
      </button>

      {/* Summary always visible */}
      {summary && (
        <div className="text-[11px] text-muted-foreground/70 mb-1.5">{summary}</div>
      )}

      {/* Expanded detail */}
      {expanded && (
        <div className="space-y-2">
          {rawPreview && (
            <div>
              <div className="text-[9px] uppercase text-muted-foreground/40 mb-0.5 font-log">Raw</div>
              <div className="log-block text-[10px] leading-relaxed max-h-48 overflow-y-auto whitespace-pre-wrap">
                {rawPreview}
              </div>
            </div>
          )}
          {data && Object.keys(data).length > 0 && renderKeyValue(data)}
        </div>
      )}
    </div>
  )
}

/* ── Main StageDetail component ──────────────────────────────── */

export function StageDetail({ stage }: StageDetailProps) {
  if (!stage) {
    return (
      <div className="flex flex-col items-center justify-center h-full text-muted-foreground/30 gap-2">
        <div className="text-2xl">◎</div>
        <div className="text-xs">Select a stage to inspect</div>
      </div>
    )
  }

  const hasOutput = stage.output && Object.keys(stage.output).length > 0
  const inputSummary = stage.input_summary
  const inputPreview = stage.input_preview
  const summary = stage.summary

  // Extract special output fields for rich rendering
  const output = stage.output ?? {}
  const topHypotheses = output.top_hypotheses as Array<Record<string, unknown>> | undefined
  const recommendations = output.recommendations as Array<Record<string, unknown>> | undefined
  const questions = output.questions as Array<Record<string, unknown>> | undefined
  const fieldsDetail = output.fields_detail as Record<string, unknown> | undefined

  // LLM-specific capture fields
  const promptUserPreview = output.prompt_user_preview as string | undefined
  const promptSystem = output.prompt_system as string | undefined
  const rawResponsePreview = output.raw_response_preview as string | undefined
  const parsedKeys = output.parsed_keys as string[] | undefined

  // Filter out rendered special keys from generic output
  const genericOutput = { ...output }
  delete genericOutput.top_hypotheses
  delete genericOutput.recommendations
  delete genericOutput.questions
  delete genericOutput.fields_detail
  delete genericOutput.prompt_user_preview
  delete genericOutput.prompt_system
  delete genericOutput.raw_response_preview
  delete genericOutput.parsed_keys
  delete genericOutput.primary_finding_preview
  delete genericOutput.prompt_preview

  return (
    <div className="p-4 space-y-4">
      {/* ── HEADER ── */}
      <div className="flex items-center justify-between">
        <div>
          <div className="text-sm font-semibold text-foreground">{stage.label}</div>
          <div className="text-[10px] font-log text-muted-foreground/50 mt-0.5">
            stage: {stage.id}
            {stage.duration_ms !== undefined && (
              <span className="ml-2 text-[#EE0C5D]/70">
                {stage.duration_ms < 1
                  ? `${(stage.duration_ms * 1000).toFixed(0)}µs`
                  : stage.duration_ms < 100
                    ? `${stage.duration_ms.toFixed(1)}ms`
                    : `${Math.round(stage.duration_ms)}ms`}
              </span>
            )}
          </div>
        </div>
        <div className={`w-2.5 h-2.5 rounded-full ${
          stage.status === 'complete' ? 'bg-green-400' :
          stage.status === 'error' ? 'bg-red-400' :
          stage.status === 'running' ? 'bg-[#EE0C5D] glass-spinner' :
          stage.status === 'skipped' ? 'bg-muted-foreground/30' :
          'bg-muted-foreground/20'
        }`} />
      </div>

      {/* ── SUMMARY (one-liner) ── */}
      {summary && (
        <div className="text-xs text-foreground/80 bg-muted/20 border border-border/40 rounded px-3 py-2 leading-relaxed">
          {summary}
        </div>
      )}

      {/* ── INPUT CAPTURE ── */}
      <CapturePanel
        label="Input Capture"
        accentClass="bg-[#6C2DC7]"
        textClass="text-[#6C2DC7]/80"
        summary={inputSummary}
        rawPreview={inputPreview}
      />

      {/* ── STRUCTURED OUTPUT (rich renderers) ── */}
      {(topHypotheses && topHypotheses.length > 0) && (
        <div>
          <div className="text-[10px] text-muted-foreground/50 mb-1">Top Hypotheses</div>
          {renderHypothesesTable(topHypotheses)}
        </div>
      )}

      {fieldsDetail && Object.keys(fieldsDetail).length > 0 && (
        <div>
          <div className="text-[10px] text-muted-foreground/50 mb-1">Triage Fields Updated</div>
          {renderKeyValue(fieldsDetail)}
        </div>
      )}

      {recommendations && recommendations.length > 0 && (
        <div>
          <div className="text-[10px] text-muted-foreground/50 mb-1">Recommended Commands</div>
          <div className="space-y-1">
            {recommendations.map((r, i) => (
              <div key={i} className="flex items-center gap-2 bg-[#EE0C5D]/5 border border-[#EE0C5D]/15 rounded px-2 py-1.5">
                <span className="text-[11px] font-log text-[#EE0C5D]">{String(r.command ?? '?')}</span>
                <span className="text-[10px] text-muted-foreground/50">for</span>
                <span className="text-[10px] text-foreground/70">{String(r.evidence ?? '?')}</span>
                {r.priority ? (
                  <span className={`text-[9px] ml-auto px-1 py-0.5 rounded ${
                    String(r.priority) === 'high' ? 'bg-red-500/10 text-red-400' :
                    String(r.priority) === 'medium' ? 'bg-amber-500/10 text-amber-400' :
                    'bg-muted/20 text-muted-foreground'
                  }`}>
                    {String(r.priority)}
                  </span>
                ) : null}
              </div>
            ))}
          </div>
        </div>
      )}

      {questions && questions.length > 0 && (
        <div>
          <div className="text-[10px] text-muted-foreground/50 mb-1">Follow-up Questions</div>
          {questions.map((q, i) => (
            <div key={i} className="bg-muted/15 border border-border/30 rounded px-2.5 py-2 mb-1">
              <div className="text-[11px] text-foreground/90">{String(q.text ?? '?')}</div>
              {q.field ? <div className="text-[10px] text-muted-foreground/40 mt-0.5">→ {String(q.field)}</div> : null}
            </div>
          ))}
        </div>
      )}

      {/* ── LLM PROMPT SENT (only for llm_synthesis) ── */}
      {stage.id === 'llm_synthesis' && (promptUserPreview || promptSystem) && (
        <CapturePanel
          label="LLM Prompt Sent"
          accentClass="bg-amber-500"
          textClass="text-amber-500/80"
          summary={promptSystem ? `System + user prompt with signals, hypotheses, gaps` : undefined}
          rawPreview={[promptSystem, promptUserPreview].filter(Boolean).join('\n\n---\n\n')}
        />
      )}

      {/* ── LLM RAW RESPONSE (only for llm_synthesis) ── */}
      {stage.id === 'llm_synthesis' && rawResponsePreview && (
        <CapturePanel
          label="LLM Raw Response"
          accentClass="bg-blue-500"
          textClass="text-blue-400/80"
          summary={[output.provider, output.model, stage.duration_ms !== undefined ? `${Math.round(stage.duration_ms)}ms` : undefined].filter(Boolean).join(' / ')}
          rawPreview={rawResponsePreview}
          data={parsedKeys && parsedKeys.length > 0 ? { parsed_fields: parsedKeys } : undefined}
        />
      )}

      {/* ── OUTPUT CAPTURE ── */}
      {(hasOutput || stage.status === 'complete') && (
        <CapturePanel
          label="Output Capture"
          accentClass="bg-green-500"
          textClass="text-green-500/80"
          summary={summary}
          data={Object.keys(genericOutput).length > 0 ? genericOutput : undefined}
        />
      )}

      {/* ── ERROR SECTION ── */}
      {stage.error && (
        <div>
          <div className="flex items-center gap-1.5 mb-2">
            <div className="w-1 h-3 bg-red-500 rounded-full" />
            <span className="text-[10px] uppercase font-bold text-red-500/80 tracking-wider">Error</span>
          </div>
          <div className="text-xs text-red-400 bg-red-500/10 border border-red-500/20 rounded p-3 font-log leading-relaxed">
            {stage.error}
          </div>
        </div>
      )}

      {stage.status === 'pending' && !hasOutput && (
        <div className="text-[11px] text-muted-foreground/30 italic">
          Waiting for upstream stages…
        </div>
      )}
      {stage.status === 'running' && !hasOutput && (
        <div className="flex items-center gap-2 text-[11px] text-[#EE0C5D]/60 italic">
          <span className="glass-spinner inline-block text-sm">◉</span>
          Processing…
        </div>
      )}
      {stage.status === 'skipped' && (
        <div className="text-[11px] text-muted-foreground/30 italic">
          Skipped — not needed for this input type
        </div>
      )}
    </div>
  )
}
