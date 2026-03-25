"""
Optional API key authentication for ATL.

When the environment variable ATL_API_KEYS is set, every non-health request
must supply a matching key via the X-ATL-API-Key header.

When ATL_API_KEYS is NOT set (default for local development), authentication
is disabled and all requests are allowed through without any key check.

Usage (in routers):
    from atl.auth import require_api_key
    router = APIRouter(dependencies=[Depends(require_api_key)])

Or per-endpoint:
    @router.get("/protected", dependencies=[Depends(require_api_key)])

Configuration:
    ATL_API_KEYS=key1,key2,key3  # comma-separated list of valid keys
    (unset or empty → authentication disabled)
"""
from __future__ import annotations

import os
from functools import lru_cache

from fastapi import Header, HTTPException, status


# ---------------------------------------------------------------------------
# Key store
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _get_valid_keys() -> frozenset[str]:
    """
    Load the set of valid API keys from ATL_API_KEYS env var.

    Returns an empty frozenset when the variable is unset or empty,
    which disables authentication entirely.
    """
    raw = os.environ.get("ATL_API_KEYS", "").strip()
    if not raw:
        return frozenset()
    keys = frozenset(k.strip() for k in raw.split(",") if k.strip())
    return keys


def auth_is_enabled() -> bool:
    """Return True when API key authentication is active."""
    return len(_get_valid_keys()) > 0


# ---------------------------------------------------------------------------
# FastAPI dependency
# ---------------------------------------------------------------------------

async def require_api_key(
    x_atl_api_key: str | None = Header(default=None, alias="X-ATL-API-Key"),
) -> None:
    """
    FastAPI dependency that enforces API key authentication.

    When ATL_API_KEYS is not configured, this is a no-op (allows all requests).
    When ATL_API_KEYS is configured, the request must provide a matching key via
    the X-ATL-API-Key header.

    Raises:
        HTTPException(401): when auth is enabled and no key is provided.
        HTTPException(403): when auth is enabled and the provided key is invalid.
    """
    valid_keys = _get_valid_keys()

    # Auth disabled → pass through
    if not valid_keys:
        return

    # Auth enabled → key required
    if x_atl_api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="API key required. Provide the X-ATL-API-Key header.",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    if x_atl_api_key not in valid_keys:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid API key.",
        )


# ---------------------------------------------------------------------------
# Cache invalidation (for testing)
# ---------------------------------------------------------------------------

def _reset_key_cache() -> None:
    """Clear the cached key set. Call this in tests after changing ATL_API_KEYS."""
    _get_valid_keys.cache_clear()
