# ADR-001: Replay-First MVP

## Status
Accepted

## Context
ATL needs to analyze Check Point VPN troubleshooting sessions. The alternatives were:
1. Live SSH proxy — intercept commands in real-time
2. Replay from transcript — analyze historical sessions
3. Chat interface — open-ended conversation

## Decision
Build replay-first. The MVP ingests historical troubleshooting transcripts (pasted or uploaded), segments them into command-output turns, and replays analysis turn-by-turn.

## Rationale
- Replay requires no network access to the firewall
- Historical transcripts are immediately available (TAC engineers already save session logs)
- Allows deterministic testing via benchmark fixtures
- The canonical session format (Session → Turn → Signal) can support live proxy later through the same pipeline
- Avoids the operational complexity and security risks of live SSH proxy in MVP

## Consequences
- MVP does not support real-time session analysis
- Engineers must paste or upload their transcript
- The canonical session format must be designed to accommodate both replay and future live modes
