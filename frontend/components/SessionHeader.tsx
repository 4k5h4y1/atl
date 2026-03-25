'use client'

import type { Session } from '@/lib/types'

interface SessionHeaderProps {
  session: Session
  onUpdateMetadata?: (updates: Partial<Session>) => void
}

export function SessionHeader({ session, onUpdateMetadata: _onUpdateMetadata }: SessionHeaderProps) {
  const missingFields: string[] = []
  if (!session.peer_ip) missingFields.push('peer_ip')
  if (session.was_working_before === null) missingFields.push('was_working_before')
  if (!session.issue_mode) missingFields.push('issue_mode')
  if (!session.ike_version) missingFields.push('ike_version')

  return (
    <div className="border-b border-border p-4 bg-card">
      <div className="flex items-center justify-between mb-2">
        <h1 className="text-lg font-bold text-foreground">ATL — Session Analysis</h1>
        <span className="text-xs text-muted-foreground">{session.id.slice(0, 8)}...</span>
      </div>
      <div className="flex flex-wrap gap-4 text-sm">
        <MetaField label="Version" value={session.product_version} />
        <MetaField label="Mode" value={session.deployment_mode} />
        <MetaField label="Peer" value={session.peer_ip} missing={!session.peer_ip} />
        <MetaField label="Issue" value={session.issue_mode} missing={!session.issue_mode} />
        <MetaField label="IKE" value={session.ike_version} missing={!session.ike_version} />
        <MetaField label="Turns" value={String(session.turn_count)} />
      </div>
      {missingFields.length > 0 && (
        <div className="mt-2 text-xs text-amber-400">
          Missing context: {missingFields.join(', ')} — click to set
        </div>
      )}
    </div>
  )
}

function MetaField({ label, value, missing }: { label: string; value: string | null; missing?: boolean }) {
  return (
    <div className={`flex gap-1 ${missing ? 'text-amber-400' : 'text-muted-foreground'}`}>
      <span className="font-medium">{label}:</span>
      <span className={missing ? 'italic' : ''}>{value ?? '—'}</span>
    </div>
  )
}
