export type IssueMode = 'tunnel_down' | 'traffic_failure' | 'intermittent'
export type IkeVersion = 'ikev1' | 'ikev2' | 'unknown'
export type ParserStatus = 'parsed' | 'partial' | 'unparsed' | 'unsupported'
export type SafetyClass = 'safe_read_only' | 'transient_debug_caution' | 'blocked_config_change'
export type ConfidenceBand = 'high' | 'medium' | 'low'
export type Strength = 'strong' | 'moderate' | 'weak'

export interface Session {
  id: string
  source_type: string
  case_id: string | null
  product_version: string
  deployment_mode: string
  scenario_type: string
  issue_mode: IssueMode | null
  peer_ip: string | null
  was_working_before: boolean | null
  change_observed: boolean | null
  change_type: string | null
  issue_start_time: string | null
  business_impact: string | null
  ike_version: IkeVersion | null
  session_start: string
  session_end: string | null
  created_at: string
  updated_at: string
  turn_count: number
}

export interface Turn {
  id: string
  session_id: string
  sequence_number: number
  device_role: string | null
  host_identifier: string | null
  raw_command: string
  raw_output: string
  normalized_output: string | null
  canonical_command_family: string | null
  parser_status: ParserStatus
  parser_version: string | null
  timestamp: string | null
  replay_order: number
}

export interface Signal {
  id: string
  turn_id: string
  signal_name: string
  signal_value: string
  value_type: string
  confidence: ConfidenceBand
  extractor: string
}

export interface SupportingEvidence {
  signal_name: string
  value: string
  strength: Strength
}

export interface MissingEvidence {
  evidence: string
  command_family: string
  priority: 'high' | 'medium' | 'low'
}

export interface Hypothesis {
  id: string
  rank: number
  label: string
  confidence_band: ConfidenceBand
  supporting_evidence: SupportingEvidence[]
  contradicting_evidence: SupportingEvidence[]
  missing_evidence: MissingEvidence[]
  rationale: string
}

export interface RecommendedNextStep {
  command_family: string
  rendered_command: string
  safety_class: SafetyClass
  why_now: string
  expected_discriminator: string
  caution_notes: string[]
}

// ---------------------------------------------------------------------------
// Intelligence / Conversational types
// ---------------------------------------------------------------------------

export type ContentType =
  | 'transcript'
  | 'log_file'
  | 'single_command_output'
  | 'natural_language'
  | 'mixed'
  | 'config_snippet'
  | 'unknown'

export type LogType =
  | 'iked_elg'
  | 'vpnd_elg'
  | 'fw_monitor'
  | 'zdebug_drop'
  | 'tcpdump'
  | 'unknown_log'

export interface InputClassification {
  content_type: ContentType
  log_type: LogType | null
  detected_command_family: string | null
  detected_version: string | null
  detected_peer_ip: string | null
  confidence: ConfidenceBand
  line_count: number
  notes: string[]
}

export interface ExtractedSignal {
  signal_name: string
  signal_value: string
  value_type: string
  confidence: ConfidenceBand
  extractor: string
}

export interface TriageFieldUpdate {
  value: string | boolean | null
  confidence: ConfidenceBand
  source: string
}

export interface Question {
  field: string
  question: string
  why_it_matters: string
  input_type: 'choice' | 'text'
  options?: string[]
}

export interface TriageFieldStatus {
  value: string | boolean | null
  confidence: ConfidenceBand
  source: string
  confirmed: boolean
}

export interface ConversationStateSummary {
  session_id: string
  inputs_received: number
  triage_fields_known: number
  triage_fields_missing: string[]
  known: Record<string, TriageFieldStatus>
  has_minimum_context: boolean
  can_produce_hypotheses: boolean
  total_signals: number
  questions_asked: number
}

export interface Contradiction {
  signal_a: string
  value_a: string
  signal_b: string
  value_b: string
  description: string
}

export interface MessageResponse {
  input_classification: InputClassification
  signals_extracted: ExtractedSignal[]
  triage_updates: Record<string, TriageFieldUpdate>
  analysis: Record<string, unknown> | null
  questions: Question[]
  state_summary: ConversationStateSummary
  acknowledgment: string
  contradictions: Contradiction[]
  detected_issues: string[]
  is_degraded?: boolean
  degraded_reason?: string | null
  pipeline_stages?: string[]
}

export interface AnswerResponse {
  field_updated: string
  new_value: string | boolean | null
  analysis: Record<string, unknown> | null
  questions: Question[]
  state_summary: ConversationStateSummary
}

export interface SessionSummaryResponse {
  session_id: string
  known: Record<string, TriageFieldStatus>
  missing: string[]
  total_inputs: number
  total_signals: number
  can_produce_hypotheses: boolean
  questions_asked: number
}

// Chat message for local conversation display
export type ChatRole = 'user' | 'atl'

export interface ChatMessage {
  id: string
  role: ChatRole
  content: string               // raw text paste or answer
  timestamp: string
  messageResponse?: MessageResponse
  answerResponse?: AnswerResponse
  isError?: boolean
}

// ---------------------------------------------------------------------------
// Multi-LLM Provider types
// ---------------------------------------------------------------------------

export interface LLMModelInfo {
  id: string
  name: string
  context_window: number
  is_free: boolean
  notes: string
}

export interface ProviderStatus {
  provider_id: string
  display_name: string
  models: LLMModelInfo[]
  requires_api_key: boolean
  is_local: boolean
  is_free: boolean
  status: string        // ready | no_key | no_credits | unreachable | not_installed | active | unknown
  status_message: string
  setup_instructions: string
  is_active: boolean
  active_model: string | null
}

// ---------------------------------------------------------------------------
// Module types
// ---------------------------------------------------------------------------

export interface ModuleInfo {
  module_id: string
  display_name: string
  category: string      // ingestion | parsing | intelligence | reasoning | output
  description: string
  enabled: boolean
  is_required: boolean
  accepts_input: string
  produces_output: string
  depends_on: string[]
  alternatives: string[]
}

export interface PipelineRunResult {
  final_output: Record<string, unknown>
  stage_timings: Record<string, {
    status: string
    duration_ms: number
    metadata: Record<string, unknown>
    error: string | null
  }>
  total_duration_ms: number
  is_degraded: boolean
  degraded_reason: string | null
}

export interface DirectLLMResult {
  text: string
  model: string
  provider: string
  latency_ms: number | null
}

export interface PipelinePreset {
  name: string
  display: string
  description: string
  enabled_count: number
}

export interface HypothesisSnapshot {
  id: string
  session_id: string
  after_turn_id: string
  ranked_hypotheses: Hypothesis[]
  evidence_used: SupportingEvidence[]
  contradictory_evidence: SupportingEvidence[]
  missing_evidence: MissingEvidence[]
  recommended_next_step: RecommendedNextStep | null
  citations: string[]
  response_confidence: ConfidenceBand
  reasoning_trace: string | null
  contradictions: Contradiction[]
  created_at: string
  // LLM-synthesized fields (present when LLM succeeds)
  after_turn?: number
  environment?: {
    version: string
    deployment_mode: string
    environment_confidence: ConfidenceBand
  }
  triage_context?: {
    peer_ip: string | null
    issue_mode: IssueMode | null
    ike_version: IkeVersion | null
    was_working_before: boolean | null
    change_type: string | null
  }
  hypotheses?: Hypothesis[]
  decision_tree_position?: string
  _degraded?: boolean
  _degraded_reason?: string
}
