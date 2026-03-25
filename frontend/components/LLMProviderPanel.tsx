'use client'

import { useEffect, useState, useCallback } from 'react'
import { api } from '@/lib/api'
import type { ProviderStatus } from '@/lib/types'

const STATUS_COLORS: Record<string, string> = {
  active: '#22C55E',
  ready: '#22C55E',
  no_key: '#F97316',
  no_credits: '#EF4444',
  unreachable: '#EF4444',
  not_installed: '#6B7280',
  unknown: '#6B7280',
}

const STATUS_LABELS: Record<string, string> = {
  active: 'Active',
  ready: 'Ready',
  no_key: 'No API Key',
  no_credits: 'No Credits',
  unreachable: 'Unreachable',
  not_installed: 'Not Installed',
  unknown: 'Unknown',
}

const PROVIDER_ICONS: Record<string, string> = {
  anthropic: 'A',
  google: 'G',
  groq: 'Q',
  ollama: '⬡',
  openrouter: 'OR',
}

interface Props {
  open: boolean
  onClose: () => void
}

export function LLMProviderPanel({ open, onClose }: Props) {
  const [providers, setProviders] = useState<ProviderStatus[]>([])
  const [loading, setLoading] = useState(true)
  const [testing, setTesting] = useState(false)
  const [testResults, setTestResults] = useState<Record<string, { status: string; message: string }>>({})
  const [switching, setSwitching] = useState<string | null>(null)
  const [editingKey, setEditingKey] = useState<string | null>(null)
  const [keyDraft, setKeyDraft] = useState('')
  const [savingKey, setSavingKey] = useState(false)
  const [selectedModel, setSelectedModel] = useState<Record<string, string>>({})

  const loadProviders = useCallback(async () => {
    try {
      const data = await api.providers.list()
      setProviders(data)
      // init selected model for each provider
      const models: Record<string, string> = {}
      data.forEach(p => {
        models[p.provider_id] = p.active_model ?? (p.models[0]?.id ?? '')
      })
      setSelectedModel(prev => ({ ...models, ...prev }))
    } catch (e) {
      console.error('Failed to load providers', e)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (open) {
      setLoading(true)
      void loadProviders()
    }
  }, [open, loadProviders])

  async function handleSwitch(providerId: string) {
    const model = selectedModel[providerId] ?? ''
    setSwitching(providerId)
    try {
      await api.providers.setActive(providerId, model)
      await loadProviders()
    } catch (e) {
      console.error('Failed to switch provider', e)
    } finally {
      setSwitching(null)
    }
  }

  async function handleTestAll() {
    setTesting(true)
    setTestResults({})
    try {
      const results = await api.providers.healthCheckAll()
      setTestResults(results)
    } catch (e) {
      console.error('Health check failed', e)
    } finally {
      setTesting(false)
    }
  }

  async function handleSaveKey(providerId: string) {
    setSavingKey(true)
    try {
      await api.providers.updateConfig(providerId, { api_key: keyDraft })
      setEditingKey(null)
      setKeyDraft('')
      await loadProviders()
    } catch (e) {
      console.error('Failed to save key', e)
    } finally {
      setSavingKey(false)
    }
  }

  if (!open) return null

  return (
    <>
      {/* Backdrop */}
      <div
        className="fixed inset-0 z-40 bg-black/50 backdrop-blur-sm"
        onClick={onClose}
      />

      {/* Panel */}
      <div className="fixed right-0 top-0 bottom-0 z-50 w-[480px] bg-background border-l border-border flex flex-col shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between px-5 py-4 border-b border-border shrink-0">
          <div>
            <h2 className="text-sm font-bold">LLM Providers</h2>
            <p className="text-xs text-muted-foreground mt-0.5">Switch models, configure API keys</p>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => { void handleTestAll() }}
              disabled={testing}
              className="text-xs px-3 py-1.5 border border-border rounded hover:bg-muted/50 disabled:opacity-50 transition-colors"
            >
              {testing ? 'Testing…' : 'Test All'}
            </button>
            <button
              onClick={onClose}
              className="text-muted-foreground hover:text-foreground transition-colors p-1.5 rounded hover:bg-muted/50"
            >
              ✕
            </button>
          </div>
        </div>

        {/* Provider list */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3">
          {loading ? (
            <div className="text-sm text-muted-foreground text-center py-8">Loading providers…</div>
          ) : (
            providers.map(provider => {
              const isActive = provider.is_active
              const testResult = testResults[provider.provider_id]
              const testStatus = testResult?.status
              const statusColor = testStatus
                ? STATUS_COLORS[testStatus] ?? '#6B7280'
                : STATUS_COLORS[provider.status] ?? '#6B7280'
              const statusLabel = testStatus
                ? STATUS_LABELS[testStatus] ?? testStatus
                : STATUS_LABELS[provider.status] ?? provider.status

              return (
                <div
                  key={provider.provider_id}
                  className={`border rounded-lg p-4 transition-colors ${
                    isActive
                      ? 'border-[#EE0C5D]/60 bg-[#EE0C5D]/5'
                      : 'border-border bg-card/50 hover:bg-card'
                  }`}
                >
                  {/* Provider header row */}
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3">
                      {/* Icon */}
                      <div
                        className={`w-9 h-9 rounded-lg flex items-center justify-center text-xs font-bold shrink-0 ${
                          isActive ? 'bg-[#EE0C5D] text-white' : 'bg-muted text-muted-foreground'
                        }`}
                      >
                        {PROVIDER_ICONS[provider.provider_id] ?? provider.provider_id[0].toUpperCase()}
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <span className="text-sm font-medium">{provider.display_name}</span>
                          {isActive && (
                            <span className="text-[10px] px-1.5 py-0.5 bg-[#EE0C5D] text-white rounded font-medium">
                              ACTIVE
                            </span>
                          )}
                          {provider.is_free && (
                            <span className="text-[10px] px-1.5 py-0.5 bg-green-900/60 text-green-400 rounded">
                              FREE
                            </span>
                          )}
                          {provider.is_local && (
                            <span className="text-[10px] px-1.5 py-0.5 bg-blue-900/60 text-blue-400 rounded">
                              LOCAL
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5 mt-0.5">
                          <span
                            className="w-1.5 h-1.5 rounded-full shrink-0"
                            style={{ backgroundColor: statusColor }}
                          />
                          <span className="text-[11px] text-muted-foreground">{statusLabel}</span>
                          {testResult?.message && (
                            <span className="text-[10px] text-muted-foreground/60 truncate max-w-[180px]">
                              — {testResult.message}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    {/* Switch button */}
                    {!isActive && (
                      <button
                        onClick={() => { void handleSwitch(provider.provider_id) }}
                        disabled={switching === provider.provider_id}
                        className="btn-secondary text-xs px-3 py-1.5 shrink-0 disabled:opacity-50"
                      >
                        {switching === provider.provider_id ? 'Switching…' : 'Use This'}
                      </button>
                    )}
                  </div>

                  {/* Model selector */}
                  {provider.models.length > 0 && (
                    <div className="mt-3">
                      <label className="text-[10px] text-muted-foreground uppercase tracking-wide block mb-1">
                        Model
                      </label>
                      <select
                        value={selectedModel[provider.provider_id] ?? ''}
                        onChange={e =>
                          setSelectedModel(prev => ({ ...prev, [provider.provider_id]: e.target.value }))
                        }
                        className="w-full text-xs bg-background border border-border rounded px-2 py-1.5 text-foreground focus:outline-none focus:border-[#6C2DC7]/60"
                      >
                        {provider.models.map(m => (
                          <option key={m.id} value={m.id}>
                            {m.name}
                            {m.is_free ? ' (free)' : ''}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}

                  {/* API key section */}
                  {provider.requires_api_key && (
                    <div className="mt-3">
                      {editingKey === provider.provider_id ? (
                        <div className="flex gap-2">
                          <input
                            type="password"
                            value={keyDraft}
                            onChange={e => setKeyDraft(e.target.value)}
                            placeholder="sk-…"
                            className="flex-1 text-xs bg-background border border-border rounded px-2 py-1.5 font-log text-foreground focus:outline-none focus:border-[#6C2DC7]/60"
                            autoFocus
                          />
                          <button
                            onClick={() => { void handleSaveKey(provider.provider_id) }}
                            disabled={savingKey || !keyDraft}
                            className="text-xs px-2.5 py-1.5 bg-[#EE0C5D] text-white rounded disabled:opacity-50 hover:bg-[#d40a52] transition-colors"
                          >
                            {savingKey ? '…' : 'Save'}
                          </button>
                          <button
                            onClick={() => { setEditingKey(null); setKeyDraft('') }}
                            className="text-xs px-2 py-1.5 border border-border rounded hover:bg-muted/50 transition-colors"
                          >
                            ✕
                          </button>
                        </div>
                      ) : (
                        <button
                          onClick={() => { setEditingKey(provider.provider_id); setKeyDraft('') }}
                          className="text-[11px] text-muted-foreground hover:text-foreground transition-colors underline-offset-2 hover:underline"
                        >
                          {provider.status === 'no_key' ? '+ Add API Key' : '• Update API Key'}
                        </button>
                      )}
                    </div>
                  )}

                  {/* Setup instructions */}
                  {provider.status === 'no_key' && provider.setup_instructions && editingKey !== provider.provider_id && (
                    <div className="mt-2 text-[10px] text-muted-foreground/70 bg-muted/30 rounded px-2 py-1.5">
                      {provider.setup_instructions}
                    </div>
                  )}
                </div>
              )
            })
          )}
        </div>
      </div>
    </>
  )
}
