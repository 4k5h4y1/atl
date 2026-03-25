'use client'

import { useState, useEffect } from 'react'
import type { WalkthroughStatus } from '@/hooks/useWalkthrough'
import { FileUploadZone } from './FileUploadZone'

// ---------------------------------------------------------------------------
// Hardcoded example transcripts
// ---------------------------------------------------------------------------

const EXAMPLES = [
  {
    label: 'IKEv1 Phase 1 Proposal Mismatch',
    value: `[Expert@gw-corp-01:0]# vpn debug trunc
VPN: Debug truncation enabled, max 500 lines
IKE: Starting IKEv1 negotiation with peer 203.0.113.45
IKE Phase 1: Main Mode
  Sent proposal: AES-256 / SHA256 / DH Group 14
  Received NO_PROPOSAL_CHOSEN from peer 203.0.113.45
IKE: Phase 1 failed - proposal mismatch
Tunnel to 203.0.113.45: DOWN

[Expert@gw-corp-01:0]# vpn tu tlist
Tunnels for gateway: gw-corp-01
  Peer: 203.0.113.45  State: DOWN  Last IKE: FAILED
  Community: Corp-to-Branch  SPI: N/A

[Expert@gw-corp-01:0]# fw monitor -e "accept src=203.0.113.45" -ci 10
Monitoring 10 packets...
No packets captured matching filter - no tunnel traffic`,
  },
  {
    label: 'IKEv1 Phase 2 PFS Mismatch',
    value: `[Expert@gw-corp-01:0]# vpn debug trunc
IKE Phase 1: Main Mode - COMPLETED (peer: 172.16.50.10)
  Encryption: AES-256, Auth: SHA1, DH: Group 2
IKE Phase 2: Quick Mode
  Sent proposal: ESP AES-128 SHA1 PFS Group 2
  Peer 172.16.50.10 returned: INVALID_PAYLOAD_TYPE
  Phase 2 failed: PFS group mismatch
  Local PFS: Group 2  Remote PFS: None (PFS disabled on remote)

[Expert@gw-corp-01:0]# vpn tu tlist
Peer: 172.16.50.10  State: PHASE2_FAILED
  Community: Corp-to-Remote

[Expert@gw-corp-01:0]# ike debug on
IKE debug enabled for peer 172.16.50.10
Retry in 60s - awaiting retrigger`,
  },
  {
    label: 'Tunnel Up, Traffic Failing',
    value: `[Expert@gw-corp-01:0]# vpn tu tlist
Peer: 10.20.30.5  State: ESTABLISHED  SPI: 0xABCD1234
  Community: HQ-to-DC  Enc Domain: 192.168.10.0/24 <-> 10.10.0.0/24
  Phase 1: OK  Phase 2: OK  Up since: 14h 22m

[Expert@gw-corp-01:0]# fw monitor -e "host 192.168.10.15" -ci 20
  i: 192.168.10.15 -> 10.10.0.50 TCP 443 [id: 12301]
  I: 192.168.10.15 -> 10.10.0.50 TCP 443 [id: 12301]
  o: 192.168.10.15 -> 10.10.0.50 TCP 443 [id: 12301]
  No O packet - dropped after outbound inspection

[Expert@gw-corp-01:0]# zdebug drop all
DROP: 192.168.10.15 -> 10.10.0.50 TCP: Rule 47 DENY (implicit cleanup)
DROP: 192.168.10.15 -> 10.10.0.50 TCP: Encryption domain mismatch
Packet from 192.168.10.15 not matched to any VPN community`,
  },
]

const CHECK_POINT_VERSIONS = [
  'R80.10',
  'R80.20',
  'R80.30',
  'R81',
  'R81.10',
  'R81.20',
  'R82',
  'Unknown',
]

const DEPLOYMENT_MODES = ['Standalone', 'Distributed', 'Unknown']

function defaultSessionName(): string {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  return `Session ${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())} ${pad(now.getHours())}:${pad(now.getMinutes())}`
}

export interface InputZoneProps {
  onRunWalkthrough: (opts: {
    transcriptText: string
    sessionName: string
    productVersion: string
    deploymentMode: string
  }) => void
  onRunFullAnalysis: (opts: {
    transcriptText: string
    sessionName: string
    productVersion: string
    deploymentMode: string
  }) => void
  walkthroughStatus: WalkthroughStatus
}

export function InputZone({ onRunWalkthrough, onRunFullAnalysis, walkthroughStatus }: InputZoneProps) {
  const [transcriptText, setTranscriptText] = useState('')
  const [productVersion, setProductVersion] = useState('Unknown')
  const [deploymentMode, setDeploymentMode] = useState('Unknown')
  const [sessionName, setSessionName] = useState(defaultSessionName())
  const [selectedExample, setSelectedExample] = useState('')

  // Update session name on mount (client-side only to avoid hydration mismatch)
  useEffect(() => {
    setSessionName(defaultSessionName())
  }, [])

  const isEmpty = transcriptText.trim().length === 0
  const isRunning = walkthroughStatus === 'creating_session' || walkthroughStatus === 'stepping'

  function handleExampleChange(e: React.ChangeEvent<HTMLSelectElement>) {
    const idx = parseInt(e.target.value, 10)
    setSelectedExample(e.target.value)
    if (!isNaN(idx) && EXAMPLES[idx]) {
      setTranscriptText(EXAMPLES[idx].value)
    }
  }

  function getOptions() {
    return {
      transcriptText,
      sessionName,
      productVersion,
      deploymentMode,
    }
  }

  return (
    <div className="border border-border rounded bg-card p-4 space-y-3">
      {/* Header row */}
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-bold text-foreground">Diagnostic Walkthrough</h2>
        <select
          value={selectedExample}
          onChange={handleExampleChange}
          className="text-xs bg-background border border-border rounded px-2 py-1 text-muted-foreground hover:text-foreground cursor-pointer"
          disabled={isRunning}
        >
          <option value="">Load Example...</option>
          {EXAMPLES.map((ex, i) => (
            <option key={i} value={String(i)}>
              {ex.label}
            </option>
          ))}
        </select>
      </div>

      {/* File upload */}
      <FileUploadZone
        sessionId={null}
        onFilesProcessed={(content) => setTranscriptText(content)}
        disabled={isRunning}
      />

      {/* Transcript textarea */}
      <textarea
        value={transcriptText}
        onChange={(e) => setTranscriptText(e.target.value)}
        placeholder={`Paste your Check Point VPN debug log here...\n\nExample:\n[Expert@gw-corp-01:0]# vpn tu tlist\n...\n[Expert@gw-corp-01:0]# vpn debug trunc\n...`}
        disabled={isRunning}
        className="w-full font-mono text-xs bg-background border border-border rounded p-3 text-foreground placeholder:text-muted-foreground resize-y focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
        style={{ minHeight: '180px' }}
      />

      {/* Metadata row */}
      <div className="flex flex-wrap gap-3 items-center">
        <div className="flex items-center gap-2">
          <label className="text-xs text-muted-foreground whitespace-nowrap">CP Version</label>
          <select
            value={productVersion}
            onChange={(e) => setProductVersion(e.target.value)}
            disabled={isRunning}
            className="text-xs bg-background border border-border rounded px-2 py-1 text-foreground disabled:opacity-50"
          >
            {CHECK_POINT_VERSIONS.map((v) => (
              <option key={v} value={v}>{v}</option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2">
          <label className="text-xs text-muted-foreground whitespace-nowrap">Deployment</label>
          <select
            value={deploymentMode}
            onChange={(e) => setDeploymentMode(e.target.value)}
            disabled={isRunning}
            className="text-xs bg-background border border-border rounded px-2 py-1 text-foreground disabled:opacity-50"
          >
            {DEPLOYMENT_MODES.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>

        <div className="flex items-center gap-2 flex-1 min-w-[200px]">
          <label className="text-xs text-muted-foreground whitespace-nowrap">Session Name</label>
          <input
            type="text"
            value={sessionName}
            onChange={(e) => setSessionName(e.target.value)}
            disabled={isRunning}
            className="text-xs bg-background border border-border rounded px-2 py-1 text-foreground flex-1 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:opacity-50"
          />
        </div>
      </div>

      {/* Action buttons */}
      <div className="flex items-center gap-3">
        <button
          onClick={() => onRunWalkthrough(getOptions())}
          disabled={isEmpty || isRunning}
          className="text-sm px-4 py-2 rounded bg-blue-600 text-white font-medium hover:bg-blue-500 disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
        >
          {isRunning && walkthroughStatus === 'stepping' ? (
            <>
              <span className="inline-block w-3 h-3 border-2 border-white border-t-transparent rounded-full animate-spin" />
              Running...
            </>
          ) : (
            '▶ Run Walkthrough'
          )}
        </button>

        <button
          onClick={() => onRunFullAnalysis(getOptions())}
          disabled={isEmpty || isRunning}
          className="text-sm px-4 py-2 rounded border border-border text-foreground font-medium hover:bg-accent disabled:opacity-40 disabled:cursor-not-allowed transition-colors flex items-center gap-2"
        >
          {isRunning && walkthroughStatus === 'creating_session' ? (
            <>
              <span className="inline-block w-3 h-3 border-2 border-foreground border-t-transparent rounded-full animate-spin" />
              Analyzing...
            </>
          ) : (
            '⚡ Run Full Analysis'
          )}
        </button>
      </div>
    </div>
  )
}
