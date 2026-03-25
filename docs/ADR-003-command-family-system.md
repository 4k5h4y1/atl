# ADR-003: Command Family Registry and Renderer

## Status
Accepted

## Context
The reasoning engine needs to recommend diagnostic commands. The risk was that an LLM could invent commands that don't exist, have wrong syntax, or are inappropriate for the Check Point version or device role.

## Decision
All commands are represented as "command families" in a registry. The LLM selects a family name. A version-aware renderer produces the concrete command string.

## Rationale
- LLMs cannot invent commands outside the approved registry
- Renderer handles version-specific syntax differences (R80.10 vs R81.10+)
- Device role awareness (gateway vs management) prevents recommending gateway commands on the management server
- Safety class is attached to families, not to individual command strings
- The registry is the single source of truth for what ATL can recommend

## Consequences
- Adding a new command requires updating the registry and renderer
- The renderer must be kept up to date with Check Point CLI changes
- The policy validator uses the registry to catch any LLM attempts to use unknown families
