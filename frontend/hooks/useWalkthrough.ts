'use client'

import { useState, useCallback } from 'react'
import { api } from '@/lib/api'
import type { HypothesisSnapshot } from '@/lib/types'

export type WalkthroughStatus =
  | 'idle'
  | 'creating_session'
  | 'stepping'
  | 'completed'
  | 'error'

export interface StepResult {
  stepNumber: number
  commandName: string
  snapshot: HypothesisSnapshot | null
  failed: boolean
  error?: string
}

export interface WalkthroughState {
  status: WalkthroughStatus
  sessionId: string | null
  currentStep: number
  totalSteps: number
  steps: StepResult[]
  latestSnapshot: HypothesisSnapshot | null
  error: string | null
}

export interface RunWalkthroughOptions {
  transcriptText: string
  sessionName: string
  productVersion: string
  deploymentMode: string
}

const INITIAL_STATE: WalkthroughState = {
  status: 'idle',
  sessionId: null,
  currentStep: 0,
  totalSteps: 0,
  steps: [],
  latestSnapshot: null,
  error: null,
}

/**
 * Parse a Check Point Expert shell transcript into turns.
 * Each turn is a command line + the text until the next command.
 */
function parseTranscriptIntoTurns(text: string): Array<{ command: string; output: string }> {
  const commandRegex = /\[Expert@[^\]]+\]#\s*(.+)/g
  const turns: Array<{ command: string; output: string }> = []
  const lines = text.split('\n')

  let currentCommand: string | null = null
  let currentOutputLines: string[] = []
  let inTurn = false

  for (const line of lines) {
    const match = /\[Expert@[^\]]+\]#\s*(.+)/.exec(line)
    if (match) {
      // Save previous turn
      if (inTurn && currentCommand !== null) {
        turns.push({
          command: currentCommand,
          output: currentOutputLines.join('\n').trim(),
        })
      }
      currentCommand = match[1].trim()
      currentOutputLines = []
      inTurn = true
    } else if (inTurn) {
      currentOutputLines.push(line)
    }
  }

  // Save last turn
  if (inTurn && currentCommand !== null) {
    turns.push({
      command: currentCommand,
      output: currentOutputLines.join('\n').trim(),
    })
  }

  // If no Expert@ prompts found, treat entire text as one turn
  if (turns.length === 0 && text.trim()) {
    turns.push({ command: 'raw_input', output: text.trim() })
  }

  return turns
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

export function useWalkthrough() {
  const [state, setState] = useState<WalkthroughState>(INITIAL_STATE)

  const reset = useCallback(() => {
    setState(INITIAL_STATE)
  }, [])

  const runWalkthrough = useCallback(async (options: RunWalkthroughOptions) => {
    const { transcriptText, sessionName, productVersion, deploymentMode } = options

    // Parse transcript into turns
    const turns = parseTranscriptIntoTurns(transcriptText)

    setState({
      status: 'creating_session',
      sessionId: null,
      currentStep: 0,
      totalSteps: turns.length,
      steps: [],
      latestSnapshot: null,
      error: null,
    })

    // Step 1: Create session with full transcript (backend parses it)
    let sessionId: string
    try {
      const session = await api.sessions.create({
        transcript_text: transcriptText,
        source_type: 'walkthrough',
        case_id: sessionName || undefined,
        product_version: productVersion !== 'Unknown' ? productVersion : 'unknown',
        deployment_mode: deploymentMode !== 'Unknown' ? deploymentMode.toLowerCase() : 'unknown',
        scenario_type: 'site_to_site',
      })
      sessionId = session.id
    } catch (err) {
      setState((prev) => ({
        ...prev,
        status: 'error',
        error: err instanceof Error ? err.message : 'Failed to create session',
      }))
      return
    }

    // Step 2: Step through each turn with 800ms delay
    setState((prev) => ({
      ...prev,
      status: 'stepping',
      sessionId,
      totalSteps: turns.length,
    }))

    const steps: StepResult[] = []

    for (let i = 0; i < turns.length; i++) {
      const turn = turns[i]
      const stepNumber = i + 1

      setState((prev) => ({
        ...prev,
        currentStep: stepNumber,
      }))

      let snapshot: HypothesisSnapshot | null = null
      let failed = false
      let errorMsg: string | undefined

      try {
        snapshot = await api.sessions.step(sessionId)
      } catch (err) {
        failed = true
        errorMsg = err instanceof Error ? err.message : 'Step failed'
        // Check if all turns are processed (422 = done)
        if (err instanceof Error && err.message.includes('422')) {
          // All turns processed — break out and finalize
          break
        }
      }

      const stepResult: StepResult = {
        stepNumber,
        commandName: turn.command,
        snapshot,
        failed,
        error: errorMsg,
      }

      steps.push(stepResult)

      setState((prev) => ({
        ...prev,
        steps: [...steps],
        latestSnapshot: snapshot ?? prev.latestSnapshot,
      }))

      // 800ms delay between steps (skip delay on last step)
      if (i < turns.length - 1 && !failed) {
        await sleep(800)
      }
    }

    setState((prev) => ({
      ...prev,
      status: 'completed',
      steps,
    }))
  }, [])

  const runFullAnalysis = useCallback(async (options: RunWalkthroughOptions) => {
    const { transcriptText, sessionName, productVersion, deploymentMode } = options

    setState({
      status: 'creating_session',
      sessionId: null,
      currentStep: 0,
      totalSteps: 0,
      steps: [],
      latestSnapshot: null,
      error: null,
    })

    // Create session
    let sessionId: string
    try {
      const session = await api.sessions.create({
        transcript_text: transcriptText,
        source_type: 'full_analysis',
        case_id: sessionName || undefined,
        product_version: productVersion !== 'Unknown' ? productVersion : 'unknown',
        deployment_mode: deploymentMode !== 'Unknown' ? deploymentMode.toLowerCase() : 'unknown',
        scenario_type: 'site_to_site',
      })
      sessionId = session.id
    } catch (err) {
      setState((prev) => ({
        ...prev,
        status: 'error',
        error: err instanceof Error ? err.message : 'Failed to create session',
      }))
      return
    }

    setState((prev) => ({
      ...prev,
      status: 'stepping',
      sessionId,
    }))

    // Run full analyze endpoint
    try {
      const snapshot = await api.analysis.analyze(sessionId)
      setState((prev) => ({
        ...prev,
        status: 'completed',
        latestSnapshot: snapshot,
        steps: [
          {
            stepNumber: 1,
            commandName: 'Full transcript analysis',
            snapshot,
            failed: false,
          },
        ],
        totalSteps: 1,
        currentStep: 1,
      }))
    } catch (err) {
      setState((prev) => ({
        ...prev,
        status: 'error',
        error: err instanceof Error ? err.message : 'Analysis failed',
      }))
    }
  }, [])

  return {
    state,
    runWalkthrough,
    runFullAnalysis,
    reset,
  }
}
