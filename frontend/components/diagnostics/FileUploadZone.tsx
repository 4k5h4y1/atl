'use client'

import { useState, useRef, useCallback, DragEvent, ChangeEvent } from 'react'

interface Props {
  sessionId: string | null
  onFilesProcessed: (content: string, filename: string) => void
  disabled?: boolean
}

interface FileEntry {
  file: File
  content: string
  preview: string[]
  detectedType: string
}

function detectFileType(filename: string, firstLine: string): string {
  const lower = filename.toLowerCase()
  if (lower.includes('ikev2trace')) return 'IKEv2 XML trace'
  if (lower.includes('ikev1trace') || lower.includes('ike.elg')) return 'IKEv1 packet debug'
  if (lower.includes('vpnd')) return 'VPN daemon log'
  if (lower.includes('iked') || lower.includes('.elg')) return 'IKE daemon log'
  return 'Log file'
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export function FileUploadZone({ sessionId, onFilesProcessed, disabled = false }: Props) {
  const [dragging, setDragging] = useState(false)
  const [entries, setEntries] = useState<FileEntry[]>([])
  const [selectedIdx, setSelectedIdx] = useState<number>(0)
  const inputRef = useRef<HTMLInputElement>(null)

  const ACCEPTED = ['.elg', '.elg.0', '.elg.1', '.elg.2', '.elg.3', '.elg.4',
    '.elg.5', '.elg.6', '.elg.7', '.elg.8', '.elg.9',
    '.ikev1trace', '.ikev2trace', '.txt']

  const processFiles = useCallback((files: File[]) => {
    const results: FileEntry[] = []
    let done = 0
    files.forEach((file, idx) => {
      const reader = new FileReader()
      reader.onload = e => {
        const text = (e.target?.result as string) ?? ''
        const lines = text.split('\n').filter(l => l.trim())
        const preview = lines.slice(0, 3)
        const firstLine = lines[0] ?? ''
        const detectedType = detectFileType(file.name, firstLine)
        results[idx] = { file, content: text, preview, detectedType }
        done++
        if (done === files.length) {
          setEntries(results)
          setSelectedIdx(0)
        }
      }
      reader.readAsText(file)
    })
  }, [])

  const onDragOver = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(true)
  }

  const onDragLeave = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
  }

  const onDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
    const files = Array.from(e.dataTransfer.files)
    if (files.length) processFiles(files)
  }

  const onInputChange = (e: ChangeEvent<HTMLInputElement>) => {
    const files = Array.from(e.target.files ?? [])
    if (files.length) processFiles(files)
    e.target.value = ''
  }

  const handleUse = (entry: FileEntry) => {
    onFilesProcessed(entry.content, entry.file.name)
  }

  const clearEntries = () => {
    setEntries([])
    setSelectedIdx(0)
  }

  return (
    <div className="space-y-3">
      <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
        📁 Upload Log File(s)
      </p>

      {/* Drop zone */}
      <div
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        onClick={() => !disabled && inputRef.current?.click()}
        className={[
          'rounded-lg border-2 border-dashed px-6 py-8 text-center cursor-pointer transition-colors',
          disabled ? 'opacity-50 cursor-not-allowed' : '',
          dragging
            ? 'border-[#EE0C5D] bg-[#EE0C5D]/5'
            : 'border-border hover:border-muted-foreground',
        ].join(' ')}
      >
        <p className="text-sm text-muted-foreground">
          Drop <span className="font-log text-xs">.elg</span>,{' '}
          <span className="font-log text-xs">.ikev2trace</span>,{' '}
          <span className="font-log text-xs">.ikev1trace</span>,{' '}
          <span className="font-log text-xs">.txt</span> files here
        </p>
        <p className="text-xs text-muted-foreground mt-1">
          or{' '}
          <span className="text-[#EE0C5D] underline underline-offset-2">Browse files</span>
        </p>
      </div>

      <input
        ref={inputRef}
        type="file"
        multiple
        accept=".elg,.ikev1trace,.ikev2trace,.txt"
        className="hidden"
        onChange={onInputChange}
        disabled={disabled}
      />

      {/* File entries */}
      {entries.length > 0 && (
        <div className="space-y-2">
          {entries.length > 1 && (
            <p className="text-xs text-muted-foreground">
              {entries.length} files dropped — select one to use:
            </p>
          )}
          {entries.map((entry, idx) => {
            const isSelected = idx === selectedIdx
            const isLarge = entry.file.size > 1_000_000
            return (
              <div
                key={idx}
                onClick={() => setSelectedIdx(idx)}
                className={[
                  'rounded-lg border p-3 cursor-pointer transition-colors',
                  isSelected ? 'border-[#EE0C5D] bg-[#EE0C5D]/5' : 'border-border hover:bg-muted/50',
                ].join(' ')}
              >
                <div className="flex items-center gap-2">
                  <span className="text-base">📄</span>
                  <span className="text-sm font-medium text-foreground">{entry.file.name}</span>
                  <span className="text-xs text-muted-foreground ml-auto">
                    {formatSize(entry.file.size)}
                  </span>
                </div>
                <p className="text-xs text-muted-foreground mt-0.5 ml-7">
                  Detected: <span className="text-foreground">{entry.detectedType}</span>
                </p>
                {entry.preview.length > 0 && (
                  <div className="mt-1 ml-7 log-block rounded px-2 py-1 text-xs text-muted-foreground overflow-hidden max-h-14">
                    {entry.preview.map((line, li) => (
                      <div key={li} className="truncate">{line}</div>
                    ))}
                  </div>
                )}
                {isLarge && (
                  <p className="mt-1 ml-7 text-xs text-amber-400">
                    ⚠ Large file ({(entry.file.size / (1024 * 1024)).toFixed(1)} MB) — processing may take a moment
                  </p>
                )}
              </div>
            )
          })}

          {/* Actions */}
          <div className="flex items-center gap-2 pt-1">
            <button
              onClick={() => handleUse(entries[selectedIdx])}
              disabled={disabled}
              className="btn-primary text-sm px-3 py-1.5 disabled:opacity-50"
            >
              Use This Log ▶
            </button>
            <button
              onClick={clearEntries}
              className="btn-secondary text-sm px-3 py-1.5"
            >
              Clear ✕
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
