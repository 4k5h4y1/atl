'use client'
import type { DiagnosticsStats } from '@/lib/diagnostics'

interface Props {
  stats: DiagnosticsStats | null
  activeCount: number
}

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="flex-1 min-w-[120px] border border-border rounded p-3 bg-card">
      <div className="text-xs text-muted-foreground">{label}</div>
      <div className="text-lg font-bold font-mono text-foreground mt-0.5">{value}</div>
      {sub && <div className="text-xs text-muted-foreground">{sub}</div>}
    </div>
  )
}

export function StatsBar({ stats, activeCount }: Props) {
  if (!stats) return null

  const slowestStage = Object.entries(stats.per_stage || {})
    .sort(([, a], [, b]) => b.avg_ms - a.avg_ms)[0]

  const mostFailures = Object.entries(stats.per_stage || {})
    .sort(([, a], [, b]) => b.failure_count - a.failure_count)[0]

  return (
    <div className="flex gap-2 flex-wrap">
      <Stat
        label="Total Traces"
        value={String(stats.total_traces)}
        sub={`${stats.completed_traces} completed`}
      />
      <Stat
        label="Success Rate"
        value={`${stats.success_rate_pct.toFixed(1)}%`}
        sub={`${stats.failed_traces} failed`}
      />
      <Stat
        label="Avg Duration"
        value={stats.avg_duration_ms < 1000
          ? `${stats.avg_duration_ms}ms`
          : `${(stats.avg_duration_ms / 1000).toFixed(1)}s`
        }
      />
      <Stat
        label="Active Now"
        value={String(activeCount)}
      />
      {slowestStage && (
        <Stat
          label="Slowest Stage"
          value={slowestStage[1].avg_ms < 1000 ? `${slowestStage[1].avg_ms}ms` : `${(slowestStage[1].avg_ms / 1000).toFixed(1)}s`}
          sub={slowestStage[0].replace(/_/g, ' ')}
        />
      )}
      {mostFailures && mostFailures[1].failure_count > 0 && (
        <Stat
          label="Most Failures"
          value={String(mostFailures[1].failure_count)}
          sub={mostFailures[0].replace(/_/g, ' ')}
        />
      )}
      <Stat
        label="Signals/Trace"
        value={(stats.signals_per_trace_avg || 0).toFixed(1)}
      />
    </div>
  )
}
