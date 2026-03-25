'use client'

import { usePathname } from 'next/navigation'
import { useEffect, useState } from 'react'
import { LLMProviderPanel } from './LLMProviderPanel'
import { SelfDiagnostics } from './SelfDiagnostics'

function ShieldIcon() {
  return (
    <svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M12 2L4 5.8v5.7c0 5.3 3.4 10.25 8 11.5 4.6-1.25 8-6.2 8-11.5V5.8L12 2z"
        fill="#EE0C5D"
      />
      <path
        d="M12 4.5L6.5 7.6v3.9c0 3.8 2.4 7.3 5.5 8.35 3.1-1.05 5.5-4.55 5.5-8.35V7.6L12 4.5z"
        fill="#6C2DC7"
        fillOpacity="0.6"
      />
    </svg>
  )
}

export function TopNav() {
  const pathname = usePathname()
  const [healthStatus, setHealthStatus] = useState<'ok' | 'error' | 'checking'>('checking')
  const [providerPanelOpen, setProviderPanelOpen] = useState(false)
  const [selfDiagOpen, setSelfDiagOpen] = useState(false)

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const res = await fetch('/api/v1/health')
        setHealthStatus(res.ok ? 'ok' : 'error')
      } catch {
        setHealthStatus('error')
      }
    }
    void checkHealth()
    const interval = setInterval(() => { void checkHealth() }, 30_000)
    return () => clearInterval(interval)
  }, [])

  const navLink = (href: string, label: string) => {
    const isActive = pathname === href
    return (
      <a
        href={href}
        className={`text-sm px-3 py-1.5 rounded transition-colors ${
          isActive
            ? 'text-foreground bg-muted font-medium'
            : 'text-muted-foreground hover:text-foreground hover:bg-muted/50'
        }`}
      >
        {label}
      </a>
    )
  }

  return (
    <>
    <nav className="fixed top-0 left-0 right-0 z-50 h-14 border-b border-border bg-background/95 backdrop-blur-sm">
      <div className="max-w-screen-2xl mx-auto h-full flex items-center gap-3 px-6">
        {/* Brand */}
        <a href="/" className="flex items-center gap-2.5 mr-3">
          <ShieldIcon />
          <span className="font-bold text-sm tracking-tight">
            <span style={{ color: '#EE0C5D' }}>ATL</span>
            <span className="text-muted-foreground font-normal ml-1.5">AI Tech Lead</span>
          </span>
        </a>

        {/* Nav links */}
        <div className="flex items-center gap-0.5">
          {navLink('/', 'Sessions')}
          {navLink('/glass', 'Glass Watch')}
          {navLink('/diagnostics', 'Diagnostics')}
        </div>

        <div className="flex-1" />

        {/* LLM Provider switcher */}
        <button
          onClick={() => setProviderPanelOpen(true)}
          className="flex items-center gap-1.5 text-xs px-3 py-1.5 border border-border rounded hover:bg-muted/50 transition-colors text-muted-foreground hover:text-foreground"
          title="Configure LLM providers"
        >
          <span
            className={`w-1.5 h-1.5 rounded-full shrink-0 ${
              healthStatus === 'ok' ? 'bg-green-400' : 'bg-red-400'
            }`}
          />
          LLM Providers
        </button>

        {/* System status */}
        <button
          onClick={() => setSelfDiagOpen(true)}
          className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground hover:bg-muted/50 px-2 py-1.5 rounded transition-colors"
        >
          <span
            className={`w-2 h-2 rounded-full shrink-0 ${
              healthStatus === 'ok'
                ? 'bg-green-400'
                : healthStatus === 'error'
                ? 'bg-red-400'
                : 'bg-amber-400 animate-pulse'
            }`}
          />
          <span>
            {healthStatus === 'ok'
              ? 'Backend OK'
              : healthStatus === 'error'
              ? 'Backend offline'
              : 'Connecting…'}
          </span>
        </button>
      </div>

    </nav>
    {selfDiagOpen && (
      <div className="fixed inset-0 z-40 bg-black/60 flex items-start justify-center pt-16">
        <div className="bg-background border border-border rounded-lg w-full max-w-2xl mx-4 max-h-[80vh] overflow-y-auto p-4">
          <div className="flex items-center justify-between mb-3">
            <span className="text-sm font-bold">System Diagnostics</span>
            <button onClick={() => setSelfDiagOpen(false)} className="text-muted-foreground hover:text-foreground p-1">✕</button>
          </div>
          <SelfDiagnostics autoRunQuick={true} expanded={true} />
        </div>
      </div>
    )}
    <LLMProviderPanel open={providerPanelOpen} onClose={() => setProviderPanelOpen(false)} />
    </>
  )
}
