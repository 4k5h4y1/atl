import type {
  Session,
  Turn,
  HypothesisSnapshot,
  MessageResponse,
  AnswerResponse,
  SessionSummaryResponse,
  ProviderStatus,
  ModuleInfo,
  PipelineRunResult,
  DirectLLMResult,
  PipelinePreset,
} from './types'
import type { PipelineTrace, DiagnosticsStats, DiagnosticsHealth } from './diagnostics'

const API_BASE = '/api/v1'

/**
 * Return the ATL API key from the environment, if configured.
 * Set NEXT_PUBLIC_ATL_API_KEY in .env.local to enable auth.
 * When unset, no X-ATL-API-Key header is sent (auth disabled on backend).
 */
function _getApiKeyHeaders(): Record<string, string> {
  const key =
    typeof process !== 'undefined'
      ? process.env.NEXT_PUBLIC_ATL_API_KEY ?? ''
      : ''
  return key ? { 'X-ATL-API-Key': key } : {}
}

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ..._getApiKeyHeaders(),
      ...options?.headers,
    },
    ...options,
  })
  if (!res.ok) {
    const error = await res.text()
    throw new Error(`API error ${res.status}: ${error}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  sessions: {
    list: () => apiFetch<Session[]>('/sessions'),
    get: (id: string) => apiFetch<Session>(`/sessions/${id}`),
    create: (data: {
      transcript_text: string
      source_type: string
      case_id?: string
      product_version?: string
      deployment_mode?: string
      scenario_type?: string
    }) =>
      apiFetch<Session>('/sessions', {
        method: 'POST',
        body: JSON.stringify(data),
      }),
    step: (sessionId: string) =>
      apiFetch<HypothesisSnapshot>(`/sessions/${sessionId}/step`, { method: 'POST' }),
    replay: (sessionId: string) =>
      apiFetch<HypothesisSnapshot[]>(`/sessions/${sessionId}/replay`, { method: 'POST' }),
    snapshots: (sessionId: string) =>
      apiFetch<HypothesisSnapshot[]>(`/sessions/${sessionId}/snapshots`),
    delete: (id: string) =>
      apiFetch<void>(`/sessions/${id}`, { method: 'DELETE' }),
    updateMetadata: (id: string, data: Partial<Session>) =>
      apiFetch<Session>(`/sessions/${id}/metadata`, {
        method: 'POST',
        body: JSON.stringify(data),
      }),
  },
  turns: {
    list: (sessionId: string) =>
      apiFetch<Turn[]>(`/sessions/${sessionId}/turns`),
    get: (sessionId: string, seq: number) =>
      apiFetch<Turn>(`/sessions/${sessionId}/turns/${seq}`),
  },
  analysis: {
    step: (sessionId: string) =>
      apiFetch<HypothesisSnapshot>(`/sessions/${sessionId}/step`, { method: 'POST' }),
    analyze: (sessionId: string) =>
      apiFetch<HypothesisSnapshot>(`/sessions/${sessionId}/analyze`, { method: 'POST' }),
    replay: (sessionId: string) =>
      apiFetch<HypothesisSnapshot[]>(`/sessions/${sessionId}/replay`, { method: 'POST' }),
    snapshots: (sessionId: string) =>
      apiFetch<HypothesisSnapshot[]>(`/sessions/${sessionId}/snapshots`),
  },
  feedback: {
    submit: (data: {
      snapshot_id: string
      feedback_level: string
      useful?: boolean
      followed?: boolean
      correct_direction?: boolean
      redundant?: boolean
      wrong?: boolean
      note?: string
    }) => apiFetch<{ id: string }>('/feedback', { method: 'POST', body: JSON.stringify(data) }),
  },
  intelligence: {
    message: (sessionId: string, content: string, sourceHint?: string) =>
      apiFetch<MessageResponse>(`/sessions/${sessionId}/message`, {
        method: 'POST',
        body: JSON.stringify({ content, source_hint: sourceHint ?? null }),
      }),
    answer: (sessionId: string, field: string, value: string | boolean) =>
      apiFetch<AnswerResponse>(`/sessions/${sessionId}/answer`, {
        method: 'POST',
        body: JSON.stringify({ field, value }),
      }),
    summary: (sessionId: string) =>
      apiFetch<SessionSummaryResponse>(`/sessions/${sessionId}/summary`),
  },
  diagnostics: {
    traces: (limit = 20) => apiFetch<PipelineTrace[]>(`/diagnostics/traces?limit=${limit}`),
    trace: (id: string) => apiFetch<PipelineTrace>(`/diagnostics/traces/${id}`),
    sessionTraces: (sessionId: string) => apiFetch<PipelineTrace[]>(`/diagnostics/sessions/${sessionId}/traces`),
    health: () => apiFetch<DiagnosticsHealth>(`/diagnostics/health`),
    stats: () => apiFetch<DiagnosticsStats>(`/diagnostics/stats`),
  },
  providers: {
    list: () => apiFetch<ProviderStatus[]>('/providers'),
    setActive: (providerId: string, model: string) =>
      apiFetch<{ active_provider: string; active_model: string; message: string }>(
        '/providers/active',
        { method: 'POST', body: JSON.stringify({ provider_id: providerId, model }) },
      ),
    healthCheckAll: () => apiFetch<Record<string, { status: string; message: string }>>('/providers/health'),
    healthCheckOne: (providerId: string) =>
      apiFetch<{ provider_id: string; status: string; message: string }>(`/providers/${providerId}/health`),
    updateConfig: (providerId: string, data: { api_key?: string; base_url?: string }) =>
      apiFetch<{ updated: Record<string, string>; message: string }>(
        `/providers/${providerId}/config`,
        { method: 'POST', body: JSON.stringify(data) },
      ),
  },
  modules: {
    list: () => apiFetch<ModuleInfo[]>('/modules'),
    toggle: (moduleId: string, enabled: boolean) =>
      apiFetch<{ module_id: string; enabled: boolean; message: string }>(
        `/modules/${moduleId}/toggle`,
        { method: 'POST', body: JSON.stringify({ enabled }) },
      ),
    pipelineOrder: () =>
      apiFetch<{ pipeline_order: string[]; enabled_stages: string[]; disabled_stages: string[] }>(
        '/modules/pipeline-order',
      ),
    run: (input: string, sessionId = 'pipeline_runner') =>
      apiFetch<PipelineRunResult>('/modules/run', {
        method: 'POST',
        body: JSON.stringify({ input, session_id: sessionId }),
      }),
    runDirectLLM: (input: string, systemPrompt?: string) =>
      apiFetch<DirectLLMResult>('/modules/run-direct-llm', {
        method: 'POST',
        body: JSON.stringify({ input, system_prompt: systemPrompt ?? null }),
      }),
    presets: () => apiFetch<{ presets: PipelinePreset[] }>('/modules/presets'),
    applyPreset: (presetName: string) =>
      apiFetch<{ preset: string; message: string; enabled_modules: string[] }>(
        `/modules/presets/${presetName}/apply`,
        { method: 'POST' },
      ),
  },
}
