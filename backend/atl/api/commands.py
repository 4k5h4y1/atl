"""Command-family catalogue endpoint.

Backed by the CommandFamilyRegistry (populated by atl.commands.families)
and the CommandRenderer for version-specific command rendering.
"""

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

# Import families module so it registers all 15 families into CommandFamilyRegistry
import atl.commands.families  # noqa: F401
from atl.auth import require_api_key
from atl.commands.registry import CommandFamilyRegistry
from atl.commands.renderer import CommandRenderer

router = APIRouter(
    prefix="/api/v1",
    tags=["commands"],
    dependencies=[Depends(require_api_key)],
)

_renderer = CommandRenderer()


class CommandFamilyResponse(BaseModel):
    family: str
    description: str
    example_commands: list[str]
    safety_class: str
    device_roles: list[str]
    version_range: tuple[str, str]
    caution_notes: list[str]
    rendered_command: Optional[str] = None  # version-specific rendered command if requested


@router.get("/command-families", response_model=list[CommandFamilyResponse])
async def list_command_families(
    version: Optional[str] = Query(default=None, description="Check Point OS version for rendering"),
) -> Any:
    """Return all known command families.

    If ?version=<version> is provided, each family's rendered_command field
    will contain the version-appropriate command string.
    """
    result = []
    for cf in CommandFamilyRegistry.all():
        rendered: Optional[str] = None
        if version:
            try:
                rendered = _renderer.render(cf.family, version=version)
            except KeyError:
                rendered = None

        result.append(
            CommandFamilyResponse(
                family=cf.family,
                description=cf.description,
                example_commands=cf.example_commands,
                safety_class=cf.safety_class,
                device_roles=cf.device_roles,
                version_range=cf.version_range,
                caution_notes=cf.caution_notes,
                rendered_command=rendered,
            )
        )
    return result


@router.get("/command-families/{family}", response_model=CommandFamilyResponse)
async def get_command_family(
    family: str,
    version: Optional[str] = Query(default=None, description="Check Point OS version for rendering"),
    peer_ip: Optional[str] = Query(default=None, description="Peer IP for command substitution"),
) -> Any:
    """Return details for a specific command family.

    Optionally renders the command for a given version and peer_ip context.
    """
    cf = CommandFamilyRegistry.get(family)
    if cf is None:
        raise HTTPException(status_code=404, detail=f"Command family '{family}' not found")

    rendered: Optional[str] = None
    if version:
        context: dict[str, str] = {}
        if peer_ip:
            context["peer_ip"] = peer_ip
        try:
            rendered = _renderer.render(cf.family, version=version, context=context or None)
        except KeyError:
            rendered = None

    return CommandFamilyResponse(
        family=cf.family,
        description=cf.description,
        example_commands=cf.example_commands,
        safety_class=cf.safety_class,
        device_roles=cf.device_roles,
        version_range=cf.version_range,
        caution_notes=cf.caution_notes,
        rendered_command=rendered,
    )
