'use client'

import { useState, useEffect, useCallback } from 'react'
import { api } from '@/lib/api'

interface DiagnosticCheck {
  check_id: string
  category: string
  name: string
  status: 'pass' | 'warn' | 'fail' | 'skip'
  message: string
  fix_instructions: string
  fix_command: string
  severity: 'critical' | 'warning' | 'info'
  duration_ms: number
}

interface DiagnosticReport {
  timestamp: string
  overall_status: 'healthy' | 'degraded' | 'broken'
  checks: DiagnosticCheck[]
  summary: string
  quick_fixes: string[]
}

interface Props {
  autoRunQuick?: boolean
  expanded?: boolean
}

function useRelativeTime(isoTimestamp: string | null): string {
  const [label, setLabel] = useState('')

  useEffect(() => {
    if (!isoTimestamp) return
    const update = () => {
      const diff = Math.floor((Date.now() - new Date(isoTimestamp).getTime()) / 1000)
      if (diff < 5) setLabel('Just now')
      else if (diff < 60) setLabel(`${diff} seconds ago`)
      else setLabel(`${Math.floor(diff / 60)} minutes ago`)
    }
    update()
    const id = setInterval(update, 5000)
    return () => clearInterval(id)
  }, [isoTimestamp])

  return label
}

function statusIcon(status: DiagnosticCheck['status']) {
  if (status === 'pass') return <span className="text-green-400">✅</span>
  if (status === 'warn') return <span className="text-amber-400">⚠️</span>
  if (status === 'fail') return <span className="text-red-400">❌</span>
  return <span className="text-gray-500">⬜</span>
}

function groupByCategory(checks: DiagnosticCheck[]): Record<string, DiagnosticCheck[]> {
  return checks.reduce<Record<string, DiagnosticCheck[]>>((acc, c) => {
    acc[c.category] = acc[c.category] ?? []
    acc[c.category].push(c)
    return acc
  }, {})
}

function categoryHasIssue(checks: DiagnosticCheck[]) {
  return checks.some(c => c.status === 'fail' || c.status === 'warn')
}

interface InlineKeyFormProps {
  providerId: string
  onSaved: () => void
}

function InlineKeyForm({ providerId, onSaved }: InlineKeyFormProps) {
  const [open, setOpen] = useState(false)
  const [key, setKey] = useState('')
  const [saving, setSaving] = useState(false)

  const save = async () => {
    setSaving(true)
    try {
      await api.providers.updateConfig(providerId, { api_key: key })
      setOpen(false)
      setKey('')
      onSaved()
    } finally {
      setSaving(false)
    }
  }

  if (!open) {
    return (
      <button
        onClick={() => setOpen(true)}
        className="ml-2 text-xs px-2 py-0.5 rounded border border-[#EE0C5D] text-[#EE0C5D] hover:bg-[#EE0C5D]/10"
      >
        + Add Key
      </button>
    )
  }

  return (
    <span className="ml-2 inline-flex items-center gap-1">
      <input
        type="password"
        value={key}
        onChange={e => setKey(e.target.value)}
        placeholder="sk-..."
        className="text-xs px-2 py-0.5 rounded border border-border bg-card text-foreground w-48 font-log"
      />
      <button
        onClick={save}
        disabled={saving || !key}
        className="text-xs px-2 py-0.5 rounded bg-[#EE0C5D] text-white disabled:opacity-50"
      >
        {saving ? '…' : 'Save'}
      </button>
      <button
        onClick={() => { setOpen(false); setKey('') }}
        className="text-xs text-muted-foreground hover:text-foreground"
      >
        ✕
      </button>
    </span>
  )
}

interface CheckRowProps {
  check: DiagnosticCheck
  onRecheck: () => void
}

function CheckRow({ check, onRecheck }: CheckRowProps) {
  const isLlmConfigured = /^llm\.[^.]+\.configured$/.test(check.check_id)
  const needsApiKey = check.fix_instructions?.toLowerCase().includes('api key')
  const showAddKey = isLlmConfigured && needsApiKey
  const providerId = isLlmConfigured ? check.check_id.split('.')[1] : ''

  return (
    <div className="py-1">
      <div className="flex items-start gap-1.5">
        <span className="mt-0.5 flex-shrink-0">{statusIcon(check.status)}</span>
        <span className="text-sm">
          <span className="font-medium text-foreground">{check.name}</span>
          {check.message && (
            <span className="text-muted-foreground ml-1.5">— {check.message}</span>
          )}
          {showAddKey && (
            <InlineKeyForm providerId={providerId} onSaved={onRecheck} />
          )}
        </span>
      </div>
      {(check.status === 'fail' || check.status === 'warn') && check.fix_instructions && (
        <div className="ml-7 mt-0.5">
          <p className="text-xs text-muted-foreground">{check.fix_instructions}</p>
          {check.fix_command && (
            <code className="font-log mt-0.5 inline-block text-xs bg-black/40 border border-border px-2 py-0.5 rounded text-green-300">
              {check.fix_command}
            </code>
          )}
        </div>
      )}
    </div>
  )
}

export function SelfDiagnostics({ autoRunQuick = true, expanded = false }: Props) {
  const [report, setReport] = useState<DiagnosticReport | null>(null)
  const [loading, setLoading] = useState(false)
  const [fullLoading, setFullLoading] = useState(false)
  const [lastCheckedAt, setLastCheckedAt] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  const relativeTime = useRelativeTime(lastCheckedAt)

  const runQuick = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const res = await fetch('/api/v1/self-check/quick')
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: DiagnosticReport = await res.json()
      setReport(data)
      setLastCheckedAt(new Date().toISOString())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unknown error')
    } finally {
      setLoading(false)
    }
  }, [])

  const runFull = useCallback(async () => {
    setFullLoading(true)
    setError(null)
    try {
      const res = await fetch('/api/v1/self-check')
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      const data: DiagnosticReport = await res.json()
      setReport(data)
      setLastCheckedAt(new Date().toISOString())
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unknown error')
    } finally {
      setFullLoading(false)
    }
  }, [])

  useEffect(() => {
    if (autoRunQuick) runQuick()
  }, [autoRunQuick, runQuick])

  const overallBannerClass =
    report?.overall_status === 'healthy'
      ? 'border-green-500 text-green-400'
      : report?.overall_status === 'degraded'
      ? 'border-amber-500 text-amber-400'
      : 'border-red-500 text-red-400'

  const overallLabel =
    report?.overall_status === 'healthy'
      ? '✅ HEALTHY'
      : report?.overall_status === 'degraded'
      ? '⚠️ DEGRADED'
      : '❌ BROKEN'

  const grouped = report ? groupByCategory(report.checks) : {}
  const hasIssues = report?.checks.some(c => c.status === 'fail' || c.status === 'warn') ?? false

  return (
    <div className="rounded-lg border border-border bg-card p-4 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <span className="font-semibold text-foreground">🔍 ATL System Diagnostics</span>
          {lastCheckedAt && !loading && (
            <span className="ml-3 text-xs text-muted-foreground">Last checked: {relativeTime}</span>
          )}
          {loading && (
            <span className="ml-3 text-xs text-muted-foreground animate-pulse">Checking...</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={runQuick}
            disabled={loading || fullLoading}
            className="btn-secondary text-xs px-2 py-1 disabled:opacity-50"
          >
            {loading ? '↻ Checking…' : '↻ Quick Check'}
          </button>
          <button
            onClick={runFull}
            disabled={loading || fullLoading}
            className="btn-primary text-xs px-2 py-1 disabled:opacity-50"
          >
            {fullLoading ? '⏳ Scanning…' : '▶ Run Full Check'}
          </button>
        </div>
      </div>

      {/* Full scan in-progress notice */}
      {fullLoading && (
        <div className="text-sm text-amber-400 border border-amber-500/30 bg-amber-500/10 rounded px-3 py-2">
          Running full scan... this may take up to 30 seconds
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="text-sm text-red-400 border border-red-500/30 bg-red-500/10 rounded px-3 py-2">
          Error: {error}
        </div>
      )}

      {/* Skeleton */}
      {loading && !report && (
        <div className="space-y-2 animate-pulse">
          {[...Array(4)].map((_, i) => (
            <div key={i} className="h-4 bg-muted/30 rounded w-3/4" />
          ))}
        </div>
      )}

      {/* Report */}
      {report && (
        <>
          {/* Status banner */}
          <div className={`border rounded px-3 py-2 ${overallBannerClass}`}>
            <span className="font-bold">{overallLabel}</span>
            {report.summary && <span className="ml-2 text-sm">{report.summary}</span>}
          </div>

          {/* Quick fixes */}
          {hasIssues && report.quick_fixes?.length > 0 && (
            <div>
              <div className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1">
                ━ Quick Fixes
              </div>
              <ol className="space-y-1 pl-1">
                {report.quick_fixes.slice(0, 3).map((fix, i) => (
                  <li key={i} className="flex items-start justify-between gap-2">
                    <span className="text-sm text-foreground">
                      <span className="text-muted-foreground mr-1">{i + 1}.</span>
                      {fix}
                    </span>
                    <button
                      onClick={runQuick}
                      disabled={loading}
                      className="flex-shrink-0 text-xs text-[#EE0C5D] hover:text-[#EE0C5D]/80 disabled:opacity-50"
                    >
                      Recheck ↺
                    </button>
                  </li>
                ))}
              </ol>
            </div>
          )}

          {/* Category sections */}
          {Object.entries(grouped).map(([category, checks]) => {
            const hasFailure = categoryHasIssue(checks)
            return (
              <details key={category} open={expanded || hasFailure}>
                <summary className="cursor-pointer text-xs font-semibold text-muted-foreground uppercase tracking-wide select-none hover:text-foreground py-1">
                  ━ {category}
                </summary>
                <div className="mt-1 pl-1 space-y-0.5">
                  {checks.map(check => (
                    <CheckRow key={check.check_id} check={check} onRecheck={runQuick} />
                  ))}
                </div>
              </details>
            )
          })}
        </>
      )}
    </div>
  )
}
