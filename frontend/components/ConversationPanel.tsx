'use client'

import { useState, useRef, useEffect, useCallback } from 'react'
import { api } from '@/lib/api'
import type {
  ChatMessage,
  Contradiction,
  ConversationStateSummary,
  MessageResponse,
  Question,
} from '@/lib/types'
import { ContextStatusBar } from './ContextStatusBar'
import { FileUploadZone } from './diagnostics/FileUploadZone'

interface ConversationPanelProps {
  sessionId: string
}

// ---------------------------------------------------------------------------
// Pipeline steps indicator (shown while ATL is processing)
// ---------------------------------------------------------------------------

const PIPELINE_STEPS = [
  'Classifying input…',
  'Extracting signals…',
  'Updating triage context…',
  'Running analysis…',
  'Generating questions…',
]

function PipelineStepsIndicator() {
  const [stepIdx, setStepIdx] = useState(0)

  useEffect(() => {
    const interval = setInterval(() => {
      setStepIdx(prev => (prev + 1) % PIPELINE_STEPS.length)
    }, 900)
    return () => clearInterval(interval)
  }, [])

  return (
    <div className="bg-muted/30 border border-border rounded-lg px-3 py-2 space-y-1.5 min-w-[200px]">
      {PIPELINE_STEPS.map((step, i) => {
        const isDone = i < stepIdx
        const isActive = i === stepIdx
        return (
          <div key={step} className={`flex items-center gap-2 text-[10px] transition-colors ${
            isDone
              ? 'text-green-400/60'
              : isActive
              ? 'text-foreground'
              : 'text-muted-foreground/40'
          }`}>
            <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${
              isDone ? 'bg-green-400/60' : isActive ? 'bg-primary animate-pulse' : 'bg-muted-foreground/30'
            }`} />
            {step}
          </div>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------

function ClassificationBadge({ ct, lt }: { ct: string; lt?: string | null }) {
  const label = lt ? `${ct} / ${lt.replace('_', '.')}` : ct
  const color =
    ct === 'log_file'
      ? 'bg-blue-900/40 text-blue-300 border-blue-700/40'
      : ct === 'transcript'
      ? 'bg-purple-900/40 text-purple-300 border-purple-700/40'
      : ct === 'natural_language'
      ? 'bg-teal-900/40 text-teal-300 border-teal-700/40'
      : ct === 'single_command_output'
      ? 'bg-orange-900/40 text-orange-300 border-orange-700/40'
      : 'bg-muted text-muted-foreground border-border'

  return (
    <span className={`inline-block px-1.5 py-0.5 rounded text-[10px] border font-mono ${color}`}>
      {label}
    </span>
  )
}

function SignalList({ signals }: { signals: MessageResponse['signals_extracted'] }) {
  if (!signals.length) return null
  return (
    <div className="mt-2">
      <div className="text-[10px] font-bold uppercase text-muted-foreground mb-1">
        Evidence found ({signals.length})
      </div>
      <div className="space-y-0.5 max-h-32 overflow-y-auto">
        {signals.map((s, i) => (
          <div key={i} className="flex items-center gap-2 text-xs font-log">
            <span
              className={`w-1.5 h-1.5 rounded-full shrink-0 ${
                s.confidence === 'high'
                  ? 'bg-green-400'
                  : s.confidence === 'medium'
                  ? 'bg-amber-400'
                  : 'bg-muted-foreground'
              }`}
            />
            <span className="text-muted-foreground">{s.signal_name}</span>
            <span className="text-foreground">= {s.signal_value}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function QuestionCard({
  question,
  onAnswer,
}: {
  question: Question
  onAnswer: (field: string, value: string) => void
}) {
  const [textValue, setTextValue] = useState('')

  return (
    <div className="border border-border rounded-md p-3 bg-muted/20 space-y-2">
      <div className="text-xs text-foreground">{question.question}</div>
      {question.why_it_matters && (
        <div className="text-[10px] text-muted-foreground italic">
          {question.why_it_matters}
        </div>
      )}
      {question.input_type === 'choice' && question.options ? (
        <div className="flex flex-wrap gap-1.5 mt-1">
          {question.options.map(opt => (
            <button
              key={opt}
              onClick={() => onAnswer(question.field, opt)}
              className="text-xs px-2 py-1 rounded border border-border
                         text-muted-foreground hover:text-foreground
                         hover:border-primary/60 hover:bg-muted/50 transition-colors"
            >
              {opt}
            </button>
          ))}
        </div>
      ) : (
        <div className="flex gap-1.5 mt-1">
          <input
            type="text"
            value={textValue}
            onChange={e => setTextValue(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'Enter' && textValue.trim()) {
                onAnswer(question.field, textValue.trim())
              }
            }}
            placeholder="Type your answer…"
            className="flex-1 text-xs bg-muted border border-border rounded px-2 py-1
                       text-foreground placeholder:text-muted-foreground
                       focus:outline-none focus:border-primary"
          />
          <button
            onClick={() => {
              if (textValue.trim()) onAnswer(question.field, textValue.trim())
            }}
            className="text-xs px-2 py-1 bg-primary text-primary-foreground rounded
                       hover:bg-primary/90 transition-colors"
          >
            OK
          </button>
        </div>
      )}
    </div>
  )
}

function ATLResponseCard({ msg }: { msg: ChatMessage }) {
  const resp = msg.messageResponse ?? null
  const ans = msg.answerResponse ?? null

  const classification = resp?.input_classification ?? null
  const signals = resp?.signals_extracted ?? []
  const triage = resp?.triage_updates ?? {}
  const analysis = resp?.analysis ?? ans?.analysis ?? null
  const questions = resp?.questions ?? ans?.questions ?? []
  const ack = resp?.acknowledgment ?? (ans ? `Updated ${ans.field_updated}.` : msg.content)
  const summary = resp?.state_summary ?? ans?.state_summary ?? null
  const isDegraded = resp?.is_degraded ?? false
  const pipelineStages = resp?.pipeline_stages ?? []

  return (
    <div className="space-y-2">
      {/* Degraded banner — shown prominently when no LLM is available */}
      {isDegraded && (
        <div className="rounded border border-amber-700/60 bg-amber-950/30 px-3 py-2">
          <div className="text-xs font-semibold text-amber-300">
            ⚠ No LLM provider available — showing deterministic analysis only
          </div>
          <div className="text-[10px] text-amber-400/70 mt-0.5">
            To enable full AI analysis, configure a provider via the{' '}
            <a href="/diagnostics" className="underline hover:text-amber-300">
              LLM Providers panel
            </a>{' '}
            (top navigation bar).
          </div>
        </div>
      )}

      {/* Acknowledgment */}
      <div className="text-xs text-foreground font-medium">
        {classification && (
          <ClassificationBadge
            ct={classification.content_type}
            lt={classification.log_type}
          />
        )}{' '}
        {ack}
      </div>

      {/* Signals */}
      <SignalList signals={signals} />

      {/* Triage updates */}
      {Object.keys(triage).length > 0 && (
        <div className="mt-1">
          <div className="text-[10px] font-bold uppercase text-muted-foreground mb-1">
            Triage fields updated
          </div>
          <div className="flex flex-wrap gap-1">
            {Object.entries(triage).map(([k, v]) => (
              <span
                key={k}
                className="inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded
                           bg-green-950/30 border border-green-800/30 text-green-300"
              >
                {k}: {String(v.value)}
              </span>
            ))}
          </div>
        </div>
      )}

      {/* Detected issues from log parsing */}
      {resp?.detected_issues && resp.detected_issues.length > 0 && (
        <div className="mt-2">
          <div className="text-[10px] font-bold uppercase text-amber-400/80 mb-1">
            Log Analysis
          </div>
          <div className="space-y-1">
            {resp.detected_issues.map((issue, i) => (
              <div key={i} className="text-xs text-amber-200/80 bg-amber-950/20 border border-amber-800/20 rounded px-2 py-1">
                {issue}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Contradictions */}
      {resp?.contradictions && resp.contradictions.length > 0 && (
        <div className="mt-2">
          <div className="text-[10px] font-bold uppercase text-red-400/80 mb-1">
            Contradictions detected
          </div>
          <div className="space-y-1">
            {resp.contradictions.map((c: Contradiction, i: number) => (
              <div key={i} className="text-xs text-red-200/80 bg-red-950/20 border border-red-800/20 rounded px-2 py-1">
                {c.description}
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Analysis summary */}
      {analysis && (
        <div className="mt-2">
          <div className="text-[10px] font-bold uppercase text-muted-foreground mb-1">
            {isDegraded ? 'Pre-ranked hypotheses (without LLM reasoning)' : 'Hypotheses'}
          </div>
          <div className="text-xs text-muted-foreground space-y-0.5">
            {(() => {
              const hyps =
                (analysis.ranked_hypotheses as unknown[]) ??
                (analysis.hypotheses as unknown[]) ??
                []
              if (!Array.isArray(hyps) || hyps.length === 0) {
                return <div>No hypotheses yet — need more evidence.</div>
              }
              return hyps.slice(0, 3).map((h: unknown, i: number) => {
                const hyp = h as Record<string, unknown>
                return (
                  <div key={i} className="flex items-start gap-2">
                    <span
                      className={`shrink-0 text-[10px] font-mono px-1 py-0.5 rounded mt-0.5 ${
                        hyp.confidence_band === 'high'
                          ? 'bg-red-900/40 text-red-300'
                          : hyp.confidence_band === 'medium'
                          ? 'bg-amber-900/40 text-amber-300'
                          : 'bg-muted text-muted-foreground'
                      }`}
                    >
                      #{i + 1} {String(hyp.confidence_band ?? 'low').toUpperCase()}
                    </span>
                    <div className="flex flex-col gap-0.5 min-w-0">
                      <span className="leading-tight">{String(hyp.label ?? hyp.id ?? 'Unknown hypothesis')}</span>
                      {hyp.rationale != null && (
                        <span className="text-[10px] text-muted-foreground leading-snug">
                          {String(hyp.rationale).slice(0, 120)}{String(hyp.rationale).length > 120 ? '…' : ''}
                        </span>
                      )}
                    </div>
                  </div>
                )
              })
            })()}
          </div>
          {/* Recommended next step */}
          {(analysis.recommended_next_step as Record<string, unknown> | null) && (() => {
            const ns = analysis.recommended_next_step as Record<string, unknown>
            const cmd = String(ns.rendered_command ?? ns.command_family ?? '')
            const why = String(ns.why_now ?? ns.rationale ?? '')
            const safetyClass = String(ns.safety_class ?? '')
            const isCaution = safetyClass === 'transient_debug_caution'
            return (
              <div className={`mt-2 rounded border px-2 py-1.5 ${
                isCaution ? 'bg-amber-950/20 border-amber-800/30' : 'bg-primary/5 border-primary/20'
              }`}>
                <div className="text-[10px] font-bold uppercase text-muted-foreground mb-1">
                  Next Recommended Command
                  {isCaution && <span className="ml-1 text-amber-400/80">⚠ debug caution</span>}
                </div>
                <div className="font-log text-xs text-foreground bg-black/20 rounded px-2 py-1 mb-1">
                  {cmd}
                </div>
                {why && <div className="text-[10px] text-muted-foreground">{why}</div>}
                {(ns.caution_notes as string[] | undefined)?.map((note, i) => (
                  <div key={i} className="text-[10px] text-amber-300/80 mt-0.5">⚠ {note}</div>
                ))}
              </div>
            )
          })()}
        </div>
      )}

      {/* Missing context */}
      {summary && summary.triage_fields_missing.length > 0 && !questions.length && (
        <div className="text-[10px] text-muted-foreground mt-1">
          Still need: {summary.triage_fields_missing.slice(0, 4).join(', ')}
          {summary.triage_fields_missing.length > 4 ? '…' : ''}
        </div>
      )}

      {/* Pipeline trace — collapsible, shown when stages are available */}
      {pipelineStages.length > 0 && (
        <details className="mt-2">
          <summary className="text-[10px] text-muted-foreground/60 cursor-pointer hover:text-muted-foreground select-none">
            Pipeline trace ({pipelineStages.length} stages) ▾
          </summary>
          <div className="mt-1 flex flex-wrap gap-1">
            {pipelineStages.map((stage, i) => (
              <span
                key={i}
                className="text-[9px] px-1.5 py-0.5 rounded bg-muted/20 border border-border text-muted-foreground"
              >
                {stage}
              </span>
            ))}
          </div>
        </details>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main panel
// ---------------------------------------------------------------------------

export function ConversationPanel({ sessionId }: ConversationPanelProps) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [inputText, setInputText] = useState('')
  const [loading, setLoading] = useState(false)
  const [summary, setSummary] = useState<ConversationStateSummary | null>(null)
  const [pendingQuestions, setPendingQuestions] = useState<Question[]>([])
  const [showUpload, setShowUpload] = useState(false)
  const [uploadedFile, setUploadedFile] = useState<{ name: string; size: number } | null>(null)

  const bottomRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  const addMessage = useCallback((msg: ChatMessage) => {
    setMessages(prev => [...prev, msg])
  }, [])

  const handleSend = useCallback(async () => {
    const content = inputText.trim()
    if (!content || loading) return

    const userMsg: ChatMessage = {
      id: crypto.randomUUID(),
      role: 'user',
      content,
      timestamp: new Date().toISOString(),
    }
    addMessage(userMsg)
    setInputText('')
    setLoading(true)
    setPendingQuestions([])

    try {
      const resp = await api.intelligence.message(sessionId, content)
      setSummary(resp.state_summary)
      setPendingQuestions(resp.questions)

      const atlMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'atl',
        content: resp.acknowledgment,
        timestamp: new Date().toISOString(),
        messageResponse: resp,
      }
      addMessage(atlMsg)
    } catch (e) {
      console.error('Message failed:', e)
      const errMsg = e instanceof Error ? e.message : String(e)
      const isNetwork = errMsg.includes('fetch') || errMsg.includes('network') || errMsg.includes('Failed')
      addMessage({
        id: crypto.randomUUID(),
        role: 'atl',
        content: isNetwork
          ? '⚠ Cannot reach ATL backend. Make sure the server is running on port 8000.'
          : `⚠ Error: ${errMsg.slice(0, 120)}`,
        timestamp: new Date().toISOString(),
        isError: true,
      })
    } finally {
      setLoading(false)
    }
  }, [inputText, loading, sessionId, addMessage])

  const handleAnswer = useCallback(
    async (field: string, value: string) => {
      setPendingQuestions([])
      setLoading(true)

      const userMsg: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'user',
        content: `${field}: ${value}`,
        timestamp: new Date().toISOString(),
      }
      addMessage(userMsg)

      try {
        const resp = await api.intelligence.answer(sessionId, field, value)
        setSummary(resp.state_summary)
        setPendingQuestions(resp.questions)

        const atlMsg: ChatMessage = {
          id: crypto.randomUUID(),
          role: 'atl',
          content: `Updated ${field}.`,
          timestamp: new Date().toISOString(),
          answerResponse: resp,
        }
        addMessage(atlMsg)
      } catch (e) {
        console.error('Answer failed:', e)
      } finally {
        setLoading(false)
      }
    },
    [sessionId, addMessage]
  )

  const handleQuickAnswer = useCallback(
    (field: string, value: string) => {
      void handleAnswer(field, value)
    },
    [handleAnswer]
  )

  const handleRunAnalysis = useCallback(async () => {
    setLoading(true)
    addMessage({
      id: crypto.randomUUID(),
      role: 'user',
      content: 'Run analysis now',
      timestamp: new Date().toISOString(),
    })

    try {
      const snapshot = await api.analysis.analyze(sessionId)

      const analysisPayload = {
        hypotheses: snapshot.ranked_hypotheses,
        ranked_hypotheses: snapshot.ranked_hypotheses,
        recommended_next_step: snapshot.recommended_next_step,
        contradictions: snapshot.contradictions,
        reasoning_trace: snapshot.reasoning_trace,
        response_confidence: snapshot.response_confidence,
        _degraded: (snapshot as unknown as Record<string, unknown>)._degraded ?? false,
      }

      const topHyp = snapshot.ranked_hypotheses?.[0]
      const ackText = topHyp
        ? `Analysis complete. Top hypothesis: ${topHyp.label} (${topHyp.confidence_band.toUpperCase()})`
        : 'Analysis complete. Insufficient evidence for confident hypothesis ranking.'

      addMessage({
        id: crypto.randomUUID(),
        role: 'atl',
        content: ackText,
        timestamp: new Date().toISOString(),
        messageResponse: {
          input_classification: {
            content_type: 'natural_language',
            log_type: null,
            detected_command_family: null,
            detected_version: null,
            detected_peer_ip: null,
            confidence: 'high',
            line_count: 0,
            notes: [],
          },
          signals_extracted: snapshot.evidence_used?.map(e => ({
            signal_name: e.signal_name,
            signal_value: e.value,
            value_type: 'string',
            confidence: 'high' as const,
            extractor: 'reasoning_engine',
          })) ?? [],
          triage_updates: {},
          analysis: analysisPayload,
          questions: [],
          state_summary: {
            session_id: sessionId,
            inputs_received: 0,
            triage_fields_known: 0,
            triage_fields_missing: [],
            known: {},
            has_minimum_context: true,
            can_produce_hypotheses: true,
            total_signals: 0,
            questions_asked: 0,
          },
          acknowledgment: ackText,
          contradictions: snapshot.contradictions ?? [],
          detected_issues: [],
        } as MessageResponse,
      })
    } catch (e) {
      console.error('Analysis failed:', e)
      addMessage({
        id: crypto.randomUUID(),
        role: 'atl',
        content: 'Analysis failed. Make sure the backend is running and try again.',
        timestamp: new Date().toISOString(),
      })
    } finally {
      setLoading(false)
    }
  }, [sessionId, addMessage])

  return (
    <div className="h-full flex flex-col overflow-hidden">
      {/* Context status bar */}
      <ContextStatusBar summary={summary} onQuickAnswer={handleQuickAnswer} />

      {/* Message history */}
      <div className="flex-1 overflow-y-auto p-3 space-y-3">
        {messages.length === 0 && (
          <div className="text-xs text-muted-foreground text-center py-8">
            <div className="mb-2 font-medium">ATL Chat Mode</div>
            <div>
              Paste logs, command output, or describe the issue in plain text.
              <br />
              ATL will classify, extract signals, and ask targeted questions.
            </div>
          </div>
        )}

        {messages.map(msg => (
          <div
            key={msg.id}
            className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            <div
              className={`max-w-[90%] rounded-lg px-3 py-2 text-xs ${
                msg.isError
                  ? 'bg-red-950/30 border border-red-800/50 text-red-300'
                  : msg.role === 'user'
                  ? 'bg-primary/20 border border-primary/30 text-foreground'
                  : 'bg-muted/30 border border-border text-foreground'
              }`}
            >
              {msg.role === 'user' ? (
                <pre className="whitespace-pre-wrap font-sans break-words">{msg.content}</pre>
              ) : msg.isError ? (
                <div className="text-xs leading-snug">{msg.content}</div>
              ) : (
                <ATLResponseCard msg={msg} />
              )}
            </div>
          </div>
        ))}

        {/* Pending questions */}
        {pendingQuestions.length > 0 && !loading && (
          <div className="space-y-2">
            {pendingQuestions.map((q, i) => (
              <QuestionCard key={i} question={q} onAnswer={handleAnswer} />
            ))}
          </div>
        )}

        {loading && (
          <div className="flex justify-start">
            <PipelineStepsIndicator />
          </div>
        )}

        <div ref={bottomRef} />
      </div>

      {/* Input area */}
      <div className="border-t border-border p-3 space-y-2">
        {/* File upload zone — collapsible */}
        {showUpload && (
          <FileUploadZone
            sessionId={sessionId}
            disabled={loading}
            onFilesProcessed={(content, filename) => {
              setInputText(prev => prev ? `${prev}\n\n${content}` : content)
              setUploadedFile({ name: filename, size: content.length })
              setShowUpload(false)
            }}
          />
        )}
        {/* Uploaded file chip */}
        {uploadedFile && (
          <div className="flex items-center gap-1.5 text-[10px] text-muted-foreground">
            <span className="px-2 py-0.5 rounded-full bg-muted/40 border border-border flex items-center gap-1">
              📎 {uploadedFile.name}
              <button
                onClick={() => setUploadedFile(null)}
                className="ml-1 hover:text-foreground"
                title="Remove file"
              >
                ✕
              </button>
            </span>
          </div>
        )}
        <textarea
          ref={textareaRef}
          value={inputText}
          onChange={e => setInputText(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              void handleSend()
            }
          }}
          placeholder="Paste logs, command output, or describe the issue…  (Enter to send, Shift+Enter for new line)"
          rows={4}
          className="w-full text-xs bg-muted/20 border border-border rounded px-2 py-1.5
                     text-foreground placeholder:text-muted-foreground resize-none
                     focus:outline-none focus:border-primary font-log"
        />
        <div className="flex items-center justify-between">
          <span className="text-[10px] text-muted-foreground">
            {inputText.length > 0 ? `${inputText.split('\n').length} lines` : 'Any format accepted'}
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setShowUpload(v => !v)}
              disabled={loading}
              title="Upload log file"
              className={`text-xs px-2 py-1.5 rounded transition-colors ${
                showUpload
                  ? 'bg-muted/60 text-foreground border border-border'
                  : 'text-muted-foreground hover:text-foreground hover:bg-muted/40'
              }`}
            >
              📎
            </button>
            <button
              onClick={() => void handleRunAnalysis()}
              disabled={loading}
              title="Run full analysis using all collected evidence and triage context"
              className="text-xs px-3 py-1.5 border border-primary/40 text-primary/80 rounded hover:bg-primary/10 hover:border-primary disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
            >
              {loading ? 'Analyzing…' : '⚡ Analyze'}
            </button>
            <button
              onClick={() => void handleSend()}
              disabled={!inputText.trim() || loading}
              className="text-xs px-3 py-1.5 bg-primary text-primary-foreground rounded
                         hover:bg-primary/90 disabled:opacity-40 disabled:cursor-not-allowed
                         transition-colors"
            >
              {loading ? 'Analyzing…' : 'Send'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
