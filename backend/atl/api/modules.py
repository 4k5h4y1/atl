"""
Module management API.

GET  /api/v1/modules                        — list all modules with enabled state
POST /api/v1/modules/{module_id}/toggle     — enable or disable a module
GET  /api/v1/modules/pipeline-order         — execution order respecting enabled state
POST /api/v1/modules/run                    — run pipeline with current module config
POST /api/v1/modules/run-direct-llm         — bypass pipeline, raw input to LLM
GET  /api/v1/modules/presets                — list available presets
POST /api/v1/modules/presets/{name}/apply   — apply a preset
"""
from __future__ import annotations

from typing import Any, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from atl.auth import require_api_key
from atl.modules.registry import PRESETS, get_module_registry

logger = structlog.get_logger(__name__)

router = APIRouter(
    prefix="/api/v1/modules",
    tags=["modules"],
    dependencies=[Depends(require_api_key)],
)


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class ModuleInfoResponse(BaseModel):
    module_id: str
    display_name: str
    category: str
    description: str
    enabled: bool
    is_required: bool
    accepts_input: str
    produces_output: str
    depends_on: list[str]
    alternatives: list[str]


class ToggleRequest(BaseModel):
    enabled: bool


class RunPipelineRequest(BaseModel):
    input: str
    session_id: str = "pipeline_runner"


class DirectLLMRequest(BaseModel):
    input: str
    system_prompt: Optional[str] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("", response_model=list[ModuleInfoResponse])
async def list_modules() -> Any:
    """List all pipeline modules with their current enabled/disabled state."""
    registry = get_module_registry()
    modules = registry.list_modules()
    return [
        ModuleInfoResponse(
            module_id=m.module_id,
            display_name=m.display_name,
            category=m.category.value,
            description=m.description,
            enabled=m.enabled,
            is_required=m.is_required,
            accepts_input=m.accepts_input,
            produces_output=m.produces_output,
            depends_on=m.depends_on,
            alternatives=m.alternatives,
        )
        for m in modules
    ]


@router.post("/{module_id}/toggle")
async def toggle_module(module_id: str, payload: ToggleRequest) -> Any:
    """Enable or disable a specific module."""
    registry = get_module_registry()
    try:
        registry.toggle(module_id, payload.enabled)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "module_id": module_id,
        "enabled": payload.enabled,
        "message": f"Module '{module_id}' {'enabled' if payload.enabled else 'disabled'}",
    }


@router.get("/pipeline-order")
async def get_pipeline_order() -> Any:
    """Return current module execution order with enabled state."""
    registry = get_module_registry()
    order = registry.get_pipeline_order()
    return {
        "pipeline_order": order,
        "enabled_stages": [m for m in order if registry.is_enabled(m)],
        "disabled_stages": [m for m in order if not registry.is_enabled(m)],
    }


@router.post("/run")
async def run_pipeline(payload: RunPipelineRequest) -> Any:
    """
    Run the pipeline with the current module configuration.

    This powers the Pipeline Builder's 'Run' button — it executes only the
    enabled modules and returns per-stage timing and results for the GUI.
    """
    from atl.modules.pipeline_runner import PipelineRunner
    registry = get_module_registry()
    runner = PipelineRunner(registry)

    result = await runner.run(
        raw_input=payload.input,
        session_context={"session_id": payload.session_id},
    )

    return {
        "final_output": result.final_output,
        "stage_timings": {
            mid: {
                "status": r.status,
                "duration_ms": round(r.duration_ms, 1),
                "metadata": r.metadata,
                "error": r.error,
            }
            for mid, r in result.module_results.items()
        },
        "total_duration_ms": round(result.total_duration_ms, 1),
        "is_degraded": result.is_degraded,
        "degraded_reason": result.degraded_reason,
    }


@router.post("/run-direct-llm")
async def run_direct_llm(payload: DirectLLMRequest) -> Any:
    """
    Bypass all pipeline modules and send input directly to the active LLM.

    Use this to compare raw LLM analysis vs. the structured ATL pipeline.
    """
    from atl.modules.pipeline_runner import PipelineRunner
    from atl.modules.registry import get_module_registry as _get_reg

    runner = PipelineRunner(_get_reg())
    result = await runner.run_direct_to_llm(
        raw_input=payload.input,
        system_prompt=payload.system_prompt,
    )

    if result.is_degraded and result.error:
        raise HTTPException(status_code=503, detail=result.error)

    return {
        "text": result.text,
        "model": result.model,
        "provider": result.provider,
        "latency_ms": result.latency_ms,
    }


@router.get("/presets")
async def list_presets() -> Any:
    """List available pipeline presets."""
    return {
        "presets": [
            {
                "name": "full_pipeline",
                "display": "Full Pipeline",
                "description": "All modules enabled — maximum signal extraction and AI synthesis",
                "enabled_count": sum(1 for v in PRESETS["full_pipeline"].values() if v),
            },
            {
                "name": "parse_only",
                "display": "Parse Only",
                "description": "Extract signals without LLM analysis — fast, deterministic",
                "enabled_count": sum(1 for v in PRESETS["parse_only"].values() if v),
            },
            {
                "name": "direct_to_llm",
                "display": "Direct to LLM",
                "description": "Bypass all modules — raw input goes straight to the AI model",
                "enabled_count": 0,
            },
        ]
    }


@router.post("/presets/{preset_name}/apply")
async def apply_preset(preset_name: str) -> Any:
    """Apply a named preset (full_pipeline, parse_only, direct_to_llm)."""
    registry = get_module_registry()
    try:
        registry.apply_preset(preset_name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "preset": preset_name,
        "message": f"Preset '{preset_name}' applied",
        "enabled_modules": [m for m in registry.get_pipeline_order() if registry.is_enabled(m)],
    }
