import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from atl.api import analysis, commands, evaluation, feedback, intelligence, sessions, turns
from atl.api import providers as providers_api
from atl.api import modules as modules_api
from atl.api import diagnostics_self as diagnostics_self_api
from atl.diagnostics.api import router as diagnostics_router
from atl.config import settings

# ---------------------------------------------------------------------------
# Logging configuration
# ---------------------------------------------------------------------------

def configure_logging() -> None:
    """Configure structlog with JSON output."""
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, settings.log_level.upper(), logging.INFO)
        ),
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
    )


logger = structlog.get_logger(__name__)


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

def _run_migrations() -> None:
    """Run any pending Alembic migrations at startup via subprocess."""
    import subprocess
    import pathlib

    try:
        here = pathlib.Path(__file__).resolve()
        alembic_ini = next(
            (p / "alembic.ini" for p in [here.parent, here.parent.parent, here.parent.parent.parent]
             if (p / "alembic.ini").exists()),
            None,
        )
        if alembic_ini is None:
            logger.warning("atl.migrations_skipped", error="alembic.ini not found")
            return
        result = subprocess.run(
            ["alembic", "-c", str(alembic_ini), "upgrade", "head"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0:
            logger.info("atl.migrations_applied")
        else:
            logger.warning("atl.migrations_failed", stderr=result.stderr[:200])
    except Exception as exc:
        logger.warning("atl.migrations_skipped", error=str(exc))


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    # startup
    configure_logging()
    logger.info("atl.startup", version="0.1.0", env=settings.atl_env, log_level=settings.log_level)
    _run_migrations()
    yield
    # shutdown
    logger.info("atl.shutdown")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="ATL — AI Tech Lead",
    description=(
        "Evidence-driven diagnostic copilot for Check Point TAC engineers. "
        "Tracks hypotheses, extracts signals from command output, and recommends "
        "targeted diagnostic next steps."
    ),
    version="0.1.0",
    lifespan=lifespan,
)


# ---------------------------------------------------------------------------
# Middleware — error handler (must be added before CORS)
# ---------------------------------------------------------------------------

@app.middleware("http")
async def error_handling_middleware(request: Request, call_next):
    """Return a structured 500 JSON response for any unhandled exception."""
    try:
        return await call_next(request)
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "atl.unhandled_exception",
            method=request.method,
            path=request.url.path,
            error=str(exc),
        )
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error", "type": "unhandled_exception"},
        )


# ---------------------------------------------------------------------------
# Middleware — request logging
# ---------------------------------------------------------------------------

@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Log every request with method, path, status code, and duration."""
    start = time.perf_counter()
    response: Response = await call_next(request)
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    logger.info(
        "atl.request",
        method=request.method,
        path=request.url.path,
        status=response.status_code,
        duration_ms=duration_ms,
    )
    return response


# ---------------------------------------------------------------------------
# Middleware — CORS
# ---------------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for local development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routers
# ---------------------------------------------------------------------------

app.include_router(sessions.router)
app.include_router(turns.router)
app.include_router(analysis.router)
app.include_router(feedback.router)
app.include_router(commands.router)
app.include_router(evaluation.router)
app.include_router(intelligence.router)
app.include_router(diagnostics_router)
app.include_router(providers_api.router)
app.include_router(modules_api.router)
app.include_router(diagnostics_self_api.router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------

@app.get("/health", tags=["health"])
async def health() -> dict[str, str]:
    """Liveness probe — returns 200 when the service is up."""
    return {"status": "ok", "service": "atl", "version": "0.1.0"}


@app.get("/api/v1/health", tags=["health"])
async def health_v1() -> dict[str, str]:
    """Versioned health check — used by the frontend TopNav status indicator."""
    return {"status": "ok", "service": "atl", "version": "0.1.0"}
