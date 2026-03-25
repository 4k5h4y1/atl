# ATL Admin Guide — Deployment and Operations

**Version:** 0.1.0 | **Audience:** Platform/DevOps Engineers, TAC Tooling Admins

---

## System Requirements

| Component | Requirement |
|-----------|-------------|
| Backend | Python 3.11+, Docker |
| Database | PostgreSQL 15+ (production) or SQLite (dev/test) |
| Frontend | Node.js 20+, Next.js 15 |
| LLM (optional) | Anthropic API key (claude-sonnet-4-5 model) |
| Memory | 512 MB minimum (backend), 256 MB (frontend) |
| Storage | 1 GB minimum for DB + logs |

---

## Deployment

### Local Development (Docker Compose)

```bash
# Clone repository
cd atl/

# Start all services
make dev
# Backend: http://localhost:8000
# Docs: http://localhost:8000/docs

# Start frontend separately
make frontend
# Frontend: http://localhost:3000

# Run database migrations
make migrate

# View logs
docker-compose logs -f backend
```

### Environment Variables

Create `backend/.env`:

```bash
# Required
DATABASE_URL=postgresql+asyncpg://atl:atl@localhost:5432/atl

# Optional — leave unset for degraded mode (no LLM)
ANTHROPIC_API_KEY=sk-ant-...

# Optional — API key auth (comma-separated; leave unset for open access)
ATL_API_KEYS=your-secret-key-here

# Tuning
MAX_CANDIDATES=5          # Max hypotheses returned
COMMAND_REPEAT_WINDOW=3   # Turns before same command can repeat
LOG_LEVEL=INFO
ATL_ENV=production
```

### Production Deployment Checklist

- [ ] Set `ATL_API_KEYS` to restrict access (see Authentication section)
- [ ] Set `DATABASE_URL` to a real PostgreSQL instance
- [ ] Configure backup for the PostgreSQL database
- [ ] Set `ANTHROPIC_API_KEY` if LLM synthesis is desired
- [ ] Configure HTTPS reverse proxy (nginx/Caddy)
- [ ] Set CORS `allow_origins` to the specific frontend origin (not `*`)
- [ ] Set up log aggregation (structured JSON logs from backend)

---

## Authentication

ATL supports optional API key authentication. When disabled (default), all endpoints are accessible without authentication.

### Enable Authentication

```bash
# Set one or more valid keys (comma-separated)
export ATL_API_KEYS="key-team-tac-01,key-manager-02"
```

Clients must then include the header on every API request:
```
X-ATL-API-Key: key-team-tac-01
```

The `/health` endpoint is always exempt from authentication.

### Frontend Configuration

Set the API key for the frontend:
```bash
# In frontend/.env.local
NEXT_PUBLIC_ATL_API_KEY=key-team-tac-01
```

The frontend will automatically include this key in all API requests.

### Key Rotation

1. Add the new key to `ATL_API_KEYS` alongside the old key
2. Update all clients to use the new key
3. Remove the old key from `ATL_API_KEYS`
4. Restart the backend (or trigger a reload if supported)

---

## Database Management

### Migrations

ATL uses Alembic for database schema migrations.

```bash
# Apply migrations
docker exec atl_backend python -m alembic upgrade head

# Check current migration state
docker exec atl_backend python -m alembic current

# Create a new migration
docker exec atl_backend python -m alembic revision --autogenerate -m "description"
```

### Backup

```bash
# PostgreSQL backup
pg_dump -h localhost -U atl -d atl > atl_backup_$(date +%Y%m%d).sql

# Restore
psql -h localhost -U atl -d atl < atl_backup_20240315.sql
```

---

## Monitoring

### Health Check

```bash
curl http://localhost:8000/health
# {"status": "ok", "service": "atl", "version": "0.1.0"}
```

Use this endpoint for load balancer and uptime checks.

### Logs

The backend emits structured JSON logs. Key log events:

| Event | Meaning |
|-------|---------|
| `atl.startup` | Backend started |
| `atl.request` | HTTP request completed (includes duration_ms) |
| `parser_dispatched_by_registry` | Parser selected for a command |
| `analyze_session.engine_error` | Reasoning engine failure |
| `atl.unhandled_exception` | Unexpected error — needs investigation |

### Key Metrics to Monitor

- HTTP 5xx rate (backend errors)
- HTTP 4xx rate (client errors — high rate may indicate auth issues)
- `duration_ms` for `/analyze` and `/step` endpoints (should be <2000ms)
- DB connection pool exhaustion (visible in PostgreSQL logs)

---

## Benchmark Evaluation

Run the accuracy benchmark to verify the reasoning engine is performing correctly:

```bash
make bench
# Equivalent to:
cd backend && python3 -m atl.eval.benchmark --cases atl/eval/fixtures/ --output reports/
```

Key metrics:
- **Top-3 inclusion rate**: True issue class in top 3 hypotheses (target: ≥80%)
- **Top-1 accuracy**: True issue class ranked #1 (target: ≥50%)
- **Invalid command rate**: Policy-blocked commands recommended (must be 0%)

---

## Updating the Knowledge Base

The knowledge base is in `backend/atl/knowledge/structured/entries/`. Each YAML file defines one failure scenario with its signals, evidence requirements, and next-step recommendations.

To add a new failure scenario:

1. Copy an existing entry (e.g., `ikev1_phase1_proposal_mismatch.yaml`)
2. Edit the fields — see `TROUBLESHOOTING_ENTRY_GUIDE.md` for the schema
3. Add a benchmark fixture in `backend/atl/eval/fixtures/` to test it
4. Run `make bench` to verify accuracy doesn't regress
5. Run `make test` to confirm no tests broken

---

## Troubleshooting

### Backend won't start

```bash
# Check logs
docker-compose logs backend

# Common issues:
# 1. DB not ready — run: make dev (docker-compose handles ordering)
# 2. Missing .env — copy backend/.env.example to backend/.env
# 3. Port conflict — change ports in docker-compose.yml
```

### Tests failing

```bash
# Run with verbose output
cd backend && python3 -m pytest tests/ -v --tb=long

# Run just one test module
cd backend && python3 -m pytest tests/test_api/test_health.py -v
```

### Frontend not connecting to backend

Check `frontend/next.config.js` for the backend proxy configuration. Ensure `BACKEND_URL` points to the running backend container.

### LLM not responding

- Check `ANTHROPIC_API_KEY` is set correctly
- Verify API key has usage credits remaining
- ATL degrades gracefully — it will return deterministic preranker results without the LLM

---

## Scaling Notes

- The backend is stateless per HTTP request (session state is in PostgreSQL)
- The `SessionStateManager` in-memory cache is process-local — do not run multiple backend replicas without a distributed cache or sticky sessions
- Parser dispatching is synchronous and CPU-bound; use Gunicorn workers for concurrency at scale
