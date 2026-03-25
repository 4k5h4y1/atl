# ADD TO main.py:
# from atl.api import diagnostics_self as diagnostics_self_api
# app.include_router(diagnostics_self_api.router)

"""
Self-diagnosis API.

GET  /api/v1/self-check                  — Full diagnostic report (10-30s)
GET  /api/v1/self-check/quick            — Quick critical-only check (<3s)
POST /api/v1/self-check/fix/{check_id}   — Attempt safe auto-fix
"""
from __future__ import annotations

import subprocess

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from atl.auth import require_api_key
from atl.diagnostics.self_check import SelfCheckEngine
from atl.llm.provider_registry import get_registry


# ---------------------------------------------------------------------------
# Response models
# ---------------------------------------------------------------------------

class DiagnosticCheckResponse(BaseModel):
    check_id: str
    category: str
    name: str
    status: str
    message: str
    fix_instructions: str
    fix_command: str
    severity: str
    duration_ms: float


class DiagnosticReportResponse(BaseModel):
    timestamp: str
    overall_status: str
    checks: list[DiagnosticCheckResponse]
    summary: str
    quick_fixes: list[str]


class FixResponse(BaseModel):
    fixed: bool
    message: str


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

router = APIRouter(
    prefix="/api/v1/self-check",
    tags=["self-check"],
    dependencies=[Depends(require_api_key)],
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _report_to_response(report) -> DiagnosticReportResponse:
    return DiagnosticReportResponse(
        timestamp=report.timestamp,
        overall_status=report.overall_status,
        checks=[
            DiagnosticCheckResponse(
                check_id=c.check_id,
                category=c.category,
                name=c.name,
                status=c.status,
                message=c.message,
                fix_instructions=c.fix_instructions,
                fix_command=c.fix_command,
                severity=c.severity,
                duration_ms=c.duration_ms,
            )
            for c in report.checks
        ],
        summary=report.summary,
        quick_fixes=report.quick_fixes,
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=DiagnosticReportResponse, summary="Full diagnostic report")
async def full_self_check() -> DiagnosticReportResponse:
    """
    Run all diagnostic checks across every system component.

    This may take 10–30 seconds as it tests LLM providers end-to-end.
    """
    engine = SelfCheckEngine()
    report = await engine.run_all()
    return _report_to_response(report)


@router.get("/quick", response_model=DiagnosticReportResponse, summary="Quick critical-only check")
async def quick_self_check() -> DiagnosticReportResponse:
    """
    Run only critical checks (database, LLM configuration, core dependencies).

    Designed to complete in under 3 seconds.
    """
    engine = SelfCheckEngine()
    report = await engine.run_quick()
    return _report_to_response(report)


@router.post("/fix/{check_id}", response_model=FixResponse, summary="Attempt safe auto-fix")
async def attempt_fix(check_id: str) -> FixResponse:
    """
    Attempt an automated fix for a specific diagnostic check.

    Safe auto-fixes are available for:
    - `dep.*.installed`  — installs the missing Python package via pip
    - `llm.active.exists` — scans all providers and activates the first working one

    All other check IDs return instructions to follow manually.
    """
    # dep.{pkg}.installed — install via pip
    if check_id.startswith("dep.") and check_id.endswith(".installed"):
        parts = check_id.split(".")
        # check_id format: dep.<pkg_name>.installed
        # pkg_name may itself contain dots (e.g. google.genai) — everything between
        # the first and last segment
        pkg_name = ".".join(parts[1:-1])
        if not pkg_name:
            return FixResponse(
                fixed=False,
                message="Could not determine package name from check_id.",
            )
        try:
            result = subprocess.run(
                ["pip", "install", pkg_name, "--break-system-packages"],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode == 0:
                return FixResponse(
                    fixed=True,
                    message=f"Successfully installed {pkg_name}. Restart the backend for changes to take effect.",
                )
            else:
                return FixResponse(
                    fixed=False,
                    message=f"pip install failed for {pkg_name}: {result.stderr.strip()}",
                )
        except subprocess.TimeoutExpired:
            return FixResponse(
                fixed=False,
                message=f"pip install timed out for {pkg_name}. Try running manually: pip install {pkg_name}",
            )
        except Exception as exc:
            return FixResponse(
                fixed=False,
                message=f"Error running pip install for {pkg_name}: {exc}",
            )

    # llm.active.exists — find first working provider and make it active
    if check_id == "llm.active.exists":
        try:
            registry = get_registry()
            health_results: dict = await registry.health_check_all()
            working_provider: str | None = None
            for provider, result in health_results.items():
                status_val = result.get("status", "") if isinstance(result, dict) else ""
                if status_val in ("ok", "healthy", "pass"):
                    working_provider = provider
                    break

            if working_provider:
                # Attempt to switch active provider if registry supports it
                if hasattr(registry, "set_active"):
                    registry.set_active(working_provider)
                return FixResponse(
                    fixed=True,
                    message=(
                        f"Found working provider: {working_provider}. "
                        "Update ACTIVE_PROVIDER in your .env file to make this permanent."
                    ),
                )
            else:
                return FixResponse(
                    fixed=False,
                    message=(
                        "No working LLM provider found. "
                        "Get a free Groq key at console.groq.com/keys, add GROQ_API_KEY to .env, "
                        "then restart the backend."
                    ),
                )
        except Exception as exc:
            return FixResponse(
                fixed=False,
                message=f"Error scanning providers: {exc}",
            )

    # No automatic fix available
    return FixResponse(
        fixed=False,
        message=(
            "No automatic fix available for this check. "
            "Follow the fix_instructions in the diagnostic report."
        ),
    )
