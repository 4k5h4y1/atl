# ATL — AI Tech Lead

ATL is an evidence-driven diagnostic copilot for Check Point TAC engineers. It analyzes VPN debug logs (iked.elg, fw_monitor, vpnd.elg), extracts signals, tracks ranked hypotheses, and recommends targeted next troubleshooting commands.

## Quick Start

### 1. Configure environment

```bash
cp .env.example .env
# Edit .env — add at least one LLM API key (see Provider Setup below)
```

### 2. Start the backend (Docker)

```bash
make dev
# Backend API: http://localhost:8000
# API docs:    http://localhost:8000/docs
```

### 3. Start the frontend (separate terminal)

```bash
make frontend
# Opens: http://localhost:3000
```

That's it. Open http://localhost:3000 in your browser.

---

## Provider Setup — Pick One (or More)

ATL supports multiple LLM providers. **You need at least one working provider.**

| Provider | Cost | Setup |
|----------|------|-------|
| **Groq** | Free (30 req/min) | Get key at https://console.groq.com/keys → set `GROQ_API_KEY` |
| **Google Gemini** | Free (15 req/min) | Get key at https://aistudio.google.com/apikey → set `GOOGLE_API_KEY` |
| **Ollama** | Free (local) | Install from https://ollama.com, run `ollama pull llama3` |
| **OpenRouter** | Freemium | Key at https://openrouter.ai/keys → set `OPENROUTER_API_KEY` |
| **Anthropic** | Paid | Key at https://console.anthropic.com → set `ANTHROPIC_API_KEY` |

Switch the active provider at any time from the **LLM Providers** button in the top navigation bar — no restart needed.

---

## Architecture

- **Backend**: Python 3.11+ / FastAPI on port 8000
- **Frontend**: Next.js 14 on port 3000
- **Database**: PostgreSQL 16 (via Docker)
- **LLM**: Multi-provider — Anthropic, Google Gemini, Groq, Ollama, OpenRouter

### Pipeline

Every message flows through 11 toggleable stages:

```
LogDetector → InputClassifier → TriageExtractor → Segmenter → MetadataExtractor
→ ParserDispatcher → Preranker → EvidenceGap → LLMSynthesizer → OutputValidator → QuestionEngine
```

Each stage can be enabled/disabled independently from the **Pipeline Builder** in the Diagnostics page. Disabled stages pass data through unchanged.

---

## Project Structure

```
atl/
├── docker-compose.yml          # Postgres + backend
├── .env.example                # Environment variable template
├── Makefile                    # Developer workflow
├── frontend/                   # Next.js 14 app (port 3000)
│   ├── app/                    # Routes: /, /session/[id], /diagnostics
│   ├── components/             # TopNav, ConversationPanel, PipelineVisualizer, LLMProviderPanel
│   └── lib/                    # api.ts, types.ts
└── backend/
    ├── pyproject.toml
    ├── alembic.ini + alembic/   # DB migrations
    └── atl/
        ├── main.py              # FastAPI app entry
        ├── config.py            # Settings (pydantic-settings, reads .env)
        ├── api/                 # Routers: sessions, intelligence, providers, modules, diagnostics
        ├── llm/                 # Multi-provider LLM system (base_provider, client, registry)
        ├── modules/             # Module registry, pipeline runner, implementations
        ├── reasoning/           # Preranker, evidence gap, LLM synthesizer, output validator
        ├── parsers/             # Command output parsers
        └── knowledge/           # YAML troubleshooting knowledge base
```

---

## API Endpoints

Base path: `/api/v1`

### Sessions
| Method | Path | Description |
|--------|------|-------------|
| POST | `/sessions` | Create diagnostic session |
| GET | `/sessions` | List sessions |
| GET | `/sessions/{id}` | Get session |
| DELETE | `/sessions/{id}` | Delete session |
| POST | `/sessions/{id}/metadata` | Update session metadata |

### Turns & Analysis
| Method | Path | Description |
|--------|------|-------------|
| GET | `/sessions/{id}/turns` | List turns |
| POST | `/sessions/{id}/message` | Submit log/command output — runs full pipeline |
| POST | `/sessions/{id}/answer` | Answer a triage question |
| GET | `/sessions/{id}/summary` | Session context summary |
| POST | `/sessions/{id}/analyze` | Run full hypothesis analysis |
| POST | `/sessions/{id}/step` | Step through pipeline manually |
| GET | `/sessions/{id}/snapshots` | List hypothesis snapshots |

### LLM Providers
| Method | Path | Description |
|--------|------|-------------|
| GET | `/providers` | List all providers with status |
| POST | `/providers/active` | Switch active provider + model |
| GET | `/providers/health` | Health-check all providers |
| GET | `/providers/{id}/health` | Health-check one provider |
| POST | `/providers/{id}/config` | Update API key or base URL |

### Pipeline Modules
| Method | Path | Description |
|--------|------|-------------|
| GET | `/modules` | List all modules with enabled state |
| POST | `/modules/{id}/toggle` | Enable or disable a module |
| GET | `/modules/pipeline-order` | Current execution order |
| POST | `/modules/run` | Run pipeline with current config |
| POST | `/modules/run-direct-llm` | Bypass pipeline, send direct to LLM |
| GET | `/modules/presets` | List presets |
| POST | `/modules/presets/{name}/apply` | Apply preset (full_pipeline, parse_only, direct_to_llm) |

### Diagnostics & Other
| Method | Path | Description |
|--------|------|-------------|
| GET | `/diagnostics/traces` | Pipeline trace history |
| GET | `/diagnostics/traces/{id}` | Single trace |
| GET | `/diagnostics/health` | Backend health |
| POST | `/feedback` | Submit hypothesis feedback |
| GET | `/health` | Liveness probe |

---

## Developer Commands

```bash
make dev        # Start backend (Docker) on :8000
make frontend   # Install deps + start frontend dev server on :3000
make test       # Run backend test suite
make lint       # Ruff + mypy
make migrate    # Run Alembic DB migrations
make clean      # Stop and remove containers
```

### Backend-only (without Docker)
```bash
cd backend
pip install -e ".[dev]" --break-system-packages

# Optional LLM providers
pip install -e ".[llm-google]" --break-system-packages   # Google Gemini
pip install -e ".[llm-groq]" --break-system-packages      # Groq

python -m pytest tests/ -v
```
