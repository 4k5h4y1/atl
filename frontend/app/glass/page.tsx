'use client'

import { GlassWatchPipeline } from '@/components/glass/GlassWatchPipeline'

export default function GlassWatchPage() {
  return (
    <div className="h-[calc(100vh-3.5rem)] flex flex-col bg-background text-foreground overflow-hidden">
      {/* Tension Indicator Bar — the "12 o'clock gauge" */}
      <div className="px-4 py-2 border-b border-border/50 bg-gradient-to-r from-background via-muted/5 to-background flex items-center justify-between">
        <div className="flex items-center gap-3">
          {/* Mechanism icon */}
          <div className="relative">
            <div className="w-7 h-7 rounded-full border border-[#EE0C5D]/30 flex items-center justify-center">
              <div className="w-4 h-4 rounded-full border border-[#EE0C5D]/60 flex items-center justify-center glass-gear-slow">
                <div className="w-1.5 h-1.5 rounded-full bg-[#EE0C5D]" />
              </div>
            </div>
          </div>
          <div>
            <h1 className="text-sm font-bold text-foreground tracking-tight">Glass Watch</h1>
            <p className="text-[10px] text-muted-foreground/60 mt-0">
              Transparent pipeline — every stage visible
            </p>
          </div>
        </div>

        {/* Status indicators */}
        <div className="flex items-center gap-4">
          <div className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-[#EE0C5D]" />
            <span className="text-[10px] text-muted-foreground/70 font-log">SSE Live</span>
          </div>
          <div className="text-[10px] text-muted-foreground/40 font-log">
            12 stages · real-time
          </div>
        </div>
      </div>

      {/* Pipeline UI */}
      <div className="flex-1 overflow-hidden">
        <GlassWatchPipeline />
      </div>
    </div>
  )
}
