export type StageStatus = 'pending' | 'in_progress' | 'completed' | 'failed' | 'skipped' | 'warning'

export interface PipelineEvent {
  event_id: string
  session_id: string
  stage: string
  status: 'started' | 'completed' | 'failed' | 'skipped'
  started_at: string
  completed_at: string | null
  duration_ms: number | null
  input_summary: Record<string, unknown>
  output_summary: Record<string, unknown>
  details: Record<string, unknown>
  confidence: string | null
  warnings: string[]
  errors: string[]
  trace_id?: string | null
}

export interface PipelineTrace {
  trace_id: string
  session_id: string
  trigger: string
  started_at: string
  completed_at: string | null
  overall_status: 'in_progress' | 'completed' | 'failed'
  events: PipelineEvent[]
  current_stage: string | null
}

export interface DiagnosticsStats {
  total_traces: number
  completed_traces: number
  failed_traces: number
  success_rate_pct: number
  avg_duration_ms: number
  p95_duration_ms: number
  per_stage: Record<string, { avg_ms: number; failure_count: number; skip_count: number }>
  signals_per_trace_avg: number
  traces_last_hour: number
}

export interface DiagnosticsHealth {
  status: string
  total_traces: number
  active_traces: number
  last_trace_at: string | null
  failure_rate_pct: number
  stages: Record<string, { avg_ms: number; failure_count: number }>
}

export interface PipelineStageDefinition {
  id: string
  label: string
  description: string
  group: 'ingestion' | 'extraction' | 'reasoning'
}

export const PIPELINE_STAGES: PipelineStageDefinition[] = [
  { id: 'input_classification', label: 'Input Classification', description: 'Detect content type', group: 'ingestion' },
  { id: 'cleaning', label: 'Cleaning', description: 'Strip noise & ANSI codes', group: 'ingestion' },
  { id: 'segmentation', label: 'Segmentation', description: 'Split into turns', group: 'ingestion' },
  { id: 'metadata_extraction', label: 'Metadata', description: 'Extract version & topology', group: 'ingestion' },
  { id: 'command_recognition', label: 'Command Recognition', description: 'Map to known families', group: 'extraction' },
  { id: 'signal_extraction', label: 'Signal Extraction', description: 'Parse output into signals', group: 'extraction' },
  { id: 'state_update', label: 'State Update', description: 'Accumulate evidence', group: 'reasoning' },
  { id: 'knowledge_matching', label: 'Knowledge Matching', description: 'Find relevant entries', group: 'reasoning' },
  { id: 'preranking', label: 'Pre-ranking', description: 'Score hypotheses', group: 'reasoning' },
  { id: 'gap_analysis', label: 'Gap Analysis', description: 'Find missing evidence', group: 'reasoning' },
  { id: 'llm_synthesis', label: 'LLM Synthesis', description: 'Constrained reasoning', group: 'reasoning' },
  { id: 'policy_validation', label: 'Policy Check', description: 'Safety & schema validation', group: 'reasoning' },
  { id: 'response_assembly', label: 'Response Assembly', description: 'Format final output', group: 'reasoning' },
]
