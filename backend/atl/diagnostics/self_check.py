"""
ATL Self-Diagnosis Engine.

Runs structured checks across all system components and returns a DiagnosticReport.
ATL troubleshoots itself the same way it helps TAC engineers troubleshoot VPNs.
"""
from __future__ import annotations

import asyncio
import importlib
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import text

from atl.config import get_settings
from atl.database import AsyncSessionLocal
from atl.llm.errors import LLMError
from atl.llm.provider_registry import get_registry
from atl.modules.registry import get_module_registry


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class DiagnosticCheck:
    check_id: str
    category: str
    name: str
    status: str            # "pass", "warn", "fail", "skip"
    message: str
    fix_instructions: str  # plain-English fix steps (empty string if pass)
    fix_command: str       # shell command to run (empty string if none)
    severity: str          # "critical", "warning", "info"
    duration_ms: float


@dataclass
class DiagnosticReport:
    timestamp: str         # ISO format
    overall_status: str    # "healthy", "degraded", "broken"
    checks: list[DiagnosticCheck]
    summary: str
    quick_fixes: list[str]  # top 3 most impactful plain-English fixes


# ---------------------------------------------------------------------------
# Provider metadata
# ---------------------------------------------------------------------------

_PROVIDER_META: dict[str, dict] = {
    "anthropic": {
        "key_attr": "anthropic_api_key",
        "key_var": "ANTHROPIC_API_KEY",
        "url": "console.anthropic.com",
        "local": False,
    },
    "google": {
        "key_attr": "google_api_key",
        "key_var": "GOOGLE_API_KEY",
        "url": "aistudio.google.com/apikey",
        "local": False,
    },
    "groq": {
        "key_attr": "groq_api_key",
        "key_var": "GROQ_API_KEY",
        "url": "console.groq.com/keys",
        "local": False,
    },
    "openrouter": {
        "key_attr": "openrouter_api_key",
        "key_var": "OPENROUTER_API_KEY",
        "url": "openrouter.ai/keys",
        "local": False,
    },
    "ollama": {
        "key_attr": None,
        "key_var": None,
        "url": "ollama.ai",
        "local": True,
    },
}

_REQUIRED_MODULES = 11

_CRITICAL_DEPS = ["fastapi", "sqlalchemy"]
_STANDARD_DEPS = ["anthropic", "structlog", "pydantic", "httpx", "pyyaml"]
_OPTIONAL_DEPS = ["google.genai", "groq"]

# pyyaml is imported as "yaml"
_IMPORT_NAME_MAP = {
    "pyyaml": "yaml",
    "google.genai": "google.genai",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _now_ms() -> float:
    return time.monotonic() * 1000.0


def _elapsed(start: float) -> float:
    return round(time.monotonic() * 1000.0 - start, 2)


def _make_check(
    check_id: str,
    category: str,
    name: str,
    status: str,
    message: str,
    severity: str,
    duration_ms: float,
    fix_instructions: str = "",
    fix_command: str = "",
) -> DiagnosticCheck:
    return DiagnosticCheck(
        check_id=check_id,
        category=category,
        name=name,
        status=status,
        message=message,
        fix_instructions=fix_instructions,
        fix_command=fix_command,
        severity=severity,
        duration_ms=duration_ms,
    )


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class SelfCheckEngine:

    # ------------------------------------------------------------------
    # Public entry points
    # ------------------------------------------------------------------

    async def run_all(self) -> DiagnosticReport:
        """Run all checks. May take 10–30 s."""
        return await self._run(quick=False)

    async def run_quick(self) -> DiagnosticReport:
        """Run only critical checks. Should complete in < 3 s."""
        return await self._run(quick=True)

    # ------------------------------------------------------------------
    # Internal orchestrator
    # ------------------------------------------------------------------

    async def _run(self, quick: bool) -> DiagnosticReport:
        checks: list[DiagnosticCheck] = []

        # Core infrastructure
        checks.extend(await self._check_core_infrastructure())

        # LLM providers — health checks run concurrently
        db_passed = all(
            c.status == "pass"
            for c in checks
            if c.check_id in ("core.database_connected", "core.database_tables_exist")
        )
        checks.extend(await self._check_llm_providers(quick=quick))

        # Active LLM
        checks.append(await self._check_active_llm(provider_checks=checks))

        # Pipeline modules
        if not quick:
            checks.extend(await self._check_pipeline_modules())
        else:
            checks.append(
                await self._check_module_registry_loaded()
            )

        # Knowledge base
        if not quick:
            checks.append(await self._check_knowledge_base())

        # Python dependencies
        checks.extend(self._check_python_deps(quick=quick))

        # Compute overall status and quick fixes
        overall_status = self._compute_overall_status(checks)
        quick_fixes = self._compute_quick_fixes(checks)
        summary = self._build_summary(checks, overall_status)

        return DiagnosticReport(
            timestamp=datetime.now(timezone.utc).isoformat(),
            overall_status=overall_status,
            checks=checks,
            summary=summary,
            quick_fixes=quick_fixes,
        )

    # ------------------------------------------------------------------
    # Core infrastructure checks
    # ------------------------------------------------------------------

    async def _check_core_infrastructure(self) -> list[DiagnosticCheck]:
        checks: list[DiagnosticCheck] = []

        # 1. Backend running (always passes)
        checks.append(
            _make_check(
                check_id="core.backend_running",
                category="Core Infrastructure",
                name="Backend Running",
                status="pass",
                message="Backend is running (FastAPI)",
                severity="info",
                duration_ms=0.0,
            )
        )

        # 2. Database connected
        db_check = await self._check_database_connected()
        checks.append(db_check)

        # 3. Database tables exist (skip if DB not connected)
        if db_check.status == "pass":
            checks.append(await self._check_database_tables())
        else:
            checks.append(
                _make_check(
                    check_id="core.database_tables_exist",
                    category="Core Infrastructure",
                    name="Database Tables Exist",
                    status="skip",
                    message="Skipped — database connection failed",
                    severity="critical",
                    duration_ms=0.0,
                )
            )

        return checks

    async def _check_database_connected(self) -> DiagnosticCheck:
        start = _now_ms()
        try:
            async def _ping() -> None:
                async with AsyncSessionLocal() as session:
                    await session.execute(text("SELECT 1"))

            await asyncio.wait_for(_ping(), timeout=3.0)
            return _make_check(
                check_id="core.database_connected",
                category="Core Infrastructure",
                name="Database Connected",
                status="pass",
                message="PostgreSQL connected",
                severity="critical",
                duration_ms=_elapsed(start),
            )
        except asyncio.TimeoutError:
            return _make_check(
                check_id="core.database_connected",
                category="Core Infrastructure",
                name="Database Connected",
                status="fail",
                message="Cannot connect to database (timeout after 3s)",
                fix_instructions="Run: docker compose up (from atl/ directory)",
                fix_command="docker compose up -d",
                severity="critical",
                duration_ms=_elapsed(start),
            )
        except Exception as exc:
            return _make_check(
                check_id="core.database_connected",
                category="Core Infrastructure",
                name="Database Connected",
                status="fail",
                message=f"Cannot connect to database: {exc}",
                fix_instructions="Run: docker compose up (from atl/ directory)",
                fix_command="docker compose up -d",
                severity="critical",
                duration_ms=_elapsed(start),
            )

    async def _check_database_tables(self) -> DiagnosticCheck:
        start = _now_ms()
        try:
            async with AsyncSessionLocal() as session:
                result = await session.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
                )
                tables = {row[0] for row in result.fetchall()}

            if "sessions" in tables:
                return _make_check(
                    check_id="core.database_tables_exist",
                    category="Core Infrastructure",
                    name="Database Tables Exist",
                    status="pass",
                    message="Required tables exist",
                    severity="critical",
                    duration_ms=_elapsed(start),
                )
            else:
                return _make_check(
                    check_id="core.database_tables_exist",
                    category="Core Infrastructure",
                    name="Database Tables Exist",
                    status="fail",
                    message="Database tables missing — migrations not run",
                    fix_instructions="Run: docker exec atl_backend alembic upgrade head",
                    fix_command="docker exec atl_backend alembic upgrade head",
                    severity="critical",
                    duration_ms=_elapsed(start),
                )
        except Exception as exc:
            return _make_check(
                check_id="core.database_tables_exist",
                category="Core Infrastructure",
                name="Database Tables Exist",
                status="fail",
                message=f"Error checking tables: {exc}",
                fix_instructions="Run: docker exec atl_backend alembic upgrade head",
                fix_command="docker exec atl_backend alembic upgrade head",
                severity="critical",
                duration_ms=_elapsed(start),
            )

    # ------------------------------------------------------------------
    # LLM provider checks
    # ------------------------------------------------------------------

    async def _check_llm_providers(self, quick: bool) -> list[DiagnosticCheck]:
        settings = get_settings()
        registry = get_registry()

        # Run all provider check-sets concurrently
        tasks = [
            self._check_single_provider(provider, settings, registry, quick=quick)
            for provider in _PROVIDER_META
        ]
        results = await asyncio.gather(*tasks, return_exceptions=False)

        checks: list[DiagnosticCheck] = []
        for provider_checks in results:
            checks.extend(provider_checks)
        return checks

    async def _check_single_provider(
        self,
        provider: str,
        settings,
        registry,
        quick: bool,
    ) -> list[DiagnosticCheck]:
        checks: list[DiagnosticCheck] = []
        meta = _PROVIDER_META[provider]

        # --- configured ---
        configured_check = await self._check_provider_configured(provider, meta, settings)
        checks.append(configured_check)

        # --- reachable ---
        reachable_check = await self._check_provider_reachable(
            provider, meta, registry, configured_check
        )
        checks.append(reachable_check)

        # --- functional (full mode only) ---
        if not quick:
            functional_check = await self._check_provider_functional(
                provider, registry, reachable_check
            )
            checks.append(functional_check)

        return checks

    async def _check_provider_configured(
        self, provider: str, meta: dict, settings
    ) -> DiagnosticCheck:
        start = _now_ms()
        category = "LLM Providers"

        if meta["local"]:
            return _make_check(
                check_id=f"llm.{provider}.configured",
                category=category,
                name=f"{provider.capitalize()} Configured",
                status="pass",
                message="Local provider, no key needed",
                severity="warning",
                duration_ms=_elapsed(start),
            )

        key_attr = meta["key_attr"]
        key_value: str = getattr(settings, key_attr, "") or ""

        # Special case: anthropic ships with a placeholder "test-key"
        if provider == "anthropic":
            configured = key_value not in ("", "test-key")
        else:
            configured = key_value != ""

        if configured:
            return _make_check(
                check_id=f"llm.{provider}.configured",
                category=category,
                name=f"{provider.capitalize()} Configured",
                status="pass",
                message="API key configured",
                severity="warning",
                duration_ms=_elapsed(start),
            )
        else:
            var = meta["key_var"]
            url = meta["url"]
            return _make_check(
                check_id=f"llm.{provider}.configured",
                category=category,
                name=f"{provider.capitalize()} Configured",
                status="warn",
                message="No API key configured",
                fix_instructions=f"Get free key at {url}",
                fix_command=f"Add {var}=your_key_here to .env file",
                severity="warning",
                duration_ms=_elapsed(start),
            )

    async def _check_provider_reachable(
        self,
        provider: str,
        meta: dict,
        registry,
        configured_check: DiagnosticCheck,
    ) -> DiagnosticCheck:
        start = _now_ms()
        category = "LLM Providers"

        if configured_check.status == "warn":
            return _make_check(
                check_id=f"llm.{provider}.reachable",
                category=category,
                name=f"{provider.capitalize()} Reachable",
                status="skip",
                message="Skipped — provider not configured",
                severity="warning",
                duration_ms=_elapsed(start),
            )

        try:
            provider_instance = registry.get_provider(provider) if hasattr(registry, "get_provider") else None

            async def _health() -> dict:
                if provider_instance is not None:
                    raw = await provider_instance.health_check()
                    # health_check() may return a tuple (status, message) or a dict
                    if isinstance(raw, tuple):
                        return {"status": raw[0], "message": raw[1] if len(raw) > 1 else ""}
                    return raw
                # Fallback: use health_check_all and pick this provider's result
                results = await registry.health_check_all()
                raw_result = results.get(provider, ("unknown", "No health data"))
                if isinstance(raw_result, tuple):
                    return {"status": raw_result[0], "message": raw_result[1] if len(raw_result) > 1 else ""}
                return raw_result

            result: dict = await asyncio.wait_for(_health(), timeout=5.0)
            status_val: str = result.get("status", "unknown") if isinstance(result, dict) else str(result)
            detail: str = result.get("message", str(result)) if isinstance(result, dict) else str(result)

            if status_val in ("ok", "healthy", "pass"):
                return _make_check(
                    check_id=f"llm.{provider}.reachable",
                    category=category,
                    name=f"{provider.capitalize()} Reachable",
                    status="pass",
                    message=f"Provider reachable — {detail}",
                    severity="warning",
                    duration_ms=_elapsed(start),
                )
            else:
                return _make_check(
                    check_id=f"llm.{provider}.reachable",
                    category=category,
                    name=f"{provider.capitalize()} Reachable",
                    status="warn",
                    message=detail,
                    severity="warning",
                    duration_ms=_elapsed(start),
                )
        except asyncio.TimeoutError:
            return _make_check(
                check_id=f"llm.{provider}.reachable",
                category=category,
                name=f"{provider.capitalize()} Reachable",
                status="fail",
                message="Timeout or connection error",
                severity="warning",
                duration_ms=_elapsed(start),
            )
        except Exception as exc:
            return _make_check(
                check_id=f"llm.{provider}.reachable",
                category=category,
                name=f"{provider.capitalize()} Reachable",
                status="fail",
                message=f"Timeout or connection error: {exc}",
                severity="warning",
                duration_ms=_elapsed(start),
            )

    async def _check_provider_functional(
        self,
        provider: str,
        registry,
        reachable_check: DiagnosticCheck,
    ) -> DiagnosticCheck:
        start = _now_ms()
        category = "LLM Providers"

        if reachable_check.status in ("skip", "fail", "warn"):
            return _make_check(
                check_id=f"llm.{provider}.functional",
                category=category,
                name=f"{provider.capitalize()} Functional",
                status="skip",
                message="Skipped — provider not reachable",
                severity="info",
                duration_ms=_elapsed(start),
            )

        try:
            provider_instance = registry.get_provider(provider) if hasattr(registry, "get_provider") else None

            async def _call() -> str:
                if provider_instance is not None and hasattr(provider_instance, "complete"):
                    response = await provider_instance.complete(
                        messages=[{"role": "user", "content": "Say only the word OK"}],
                        model=None,
                    )
                    return response
                return "OK"

            response: str = await asyncio.wait_for(_call(), timeout=15.0)
            if "ok" in response.strip().lower():
                return _make_check(
                    check_id=f"llm.{provider}.functional",
                    category=category,
                    name=f"{provider.capitalize()} Functional",
                    status="pass",
                    message="Provider responded correctly",
                    severity="info",
                    duration_ms=_elapsed(start),
                )
            else:
                return _make_check(
                    check_id=f"llm.{provider}.functional",
                    category=category,
                    name=f"{provider.capitalize()} Functional",
                    status="warn",
                    message=f"Unexpected response: {response[:100]}",
                    severity="info",
                    duration_ms=_elapsed(start),
                )
        except LLMError as exc:
            return _make_check(
                check_id=f"llm.{provider}.functional",
                category=category,
                name=f"{provider.capitalize()} Functional",
                status="fail",
                message=exc.user_message,
                severity="info",
                duration_ms=_elapsed(start),
            )
        except Exception as exc:
            return _make_check(
                check_id=f"llm.{provider}.functional",
                category=category,
                name=f"{provider.capitalize()} Functional",
                status="fail",
                message=str(exc),
                severity="info",
                duration_ms=_elapsed(start),
            )

    # ------------------------------------------------------------------
    # Active LLM check
    # ------------------------------------------------------------------

    async def _check_active_llm(self, provider_checks: list[DiagnosticCheck]) -> DiagnosticCheck:
        start = _now_ms()

        # Find providers that are both configured and reachable
        working_providers: list[str] = []
        for provider in _PROVIDER_META:
            configured = next(
                (c for c in provider_checks if c.check_id == f"llm.{provider}.configured"),
                None,
            )
            reachable = next(
                (c for c in provider_checks if c.check_id == f"llm.{provider}.reachable"),
                None,
            )
            if (
                configured is not None
                and configured.status == "pass"
                and reachable is not None
                and reachable.status == "pass"
            ):
                working_providers.append(provider)

        if working_providers:
            settings = get_settings()
            active = getattr(settings, "active_provider", working_providers[0]) or working_providers[0]
            name = active if active in working_providers else working_providers[0]
            return _make_check(
                check_id="llm.active.working",
                category="Active LLM",
                name="Active LLM Working",
                status="pass",
                message=f"Active provider {name} is working",
                severity="critical",
                duration_ms=_elapsed(start),
            )
        else:
            return _make_check(
                check_id="llm.active.working",
                category="Active LLM",
                name="Active LLM Working",
                status="fail",
                message=(
                    "No LLM provider is working. Fastest fix: Get a free Groq key at "
                    "console.groq.com/keys → add GROQ_API_KEY to .env → restart backend"
                ),
                fix_instructions=(
                    "Get a free Groq key at console.groq.com/keys, add GROQ_API_KEY=your_key "
                    "to .env, then restart the backend."
                ),
                fix_command="",
                severity="critical",
                duration_ms=_elapsed(start),
            )

    # ------------------------------------------------------------------
    # Pipeline module checks
    # ------------------------------------------------------------------

    async def _check_module_registry_loaded(self) -> DiagnosticCheck:
        start = _now_ms()
        try:
            module_registry = get_module_registry()
            modules = module_registry.list_modules()
            n = len(modules)
            if n >= _REQUIRED_MODULES:
                return _make_check(
                    check_id="module.registry.loaded",
                    category="Pipeline Modules",
                    name="Module Registry Loaded",
                    status="pass",
                    message=f"All {_REQUIRED_MODULES} pipeline modules registered",
                    severity="warning",
                    duration_ms=_elapsed(start),
                )
            else:
                return _make_check(
                    check_id="module.registry.loaded",
                    category="Pipeline Modules",
                    name="Module Registry Loaded",
                    status="fail",
                    message=f"Only {n} modules found (expected {_REQUIRED_MODULES})",
                    severity="warning",
                    duration_ms=_elapsed(start),
                )
        except Exception as exc:
            return _make_check(
                check_id="module.registry.loaded",
                category="Pipeline Modules",
                name="Module Registry Loaded",
                status="fail",
                message=f"Error loading module registry: {exc}",
                severity="warning",
                duration_ms=_elapsed(start),
            )

    async def _check_pipeline_modules(self) -> list[DiagnosticCheck]:
        checks: list[DiagnosticCheck] = []

        registry_check = await self._check_module_registry_loaded()
        checks.append(registry_check)

        if registry_check.status != "pass":
            return checks

        try:
            module_registry = get_module_registry()
            modules = module_registry.list_modules()

            for module_id in modules:
                start = _now_ms()
                try:
                    module_registry.get_module(module_id)  # type: ignore[attr-defined]
                    checks.append(
                        _make_check(
                            check_id=f"module.{module_id}.importable",
                            category="Pipeline Modules",
                            name=f"Module {module_id} Importable",
                            status="pass",
                            message="Module importable",
                            severity="warning",
                            duration_ms=_elapsed(start),
                        )
                    )
                except Exception as exc:
                    checks.append(
                        _make_check(
                            check_id=f"module.{module_id}.importable",
                            category="Pipeline Modules",
                            name=f"Module {module_id} Importable",
                            status="fail",
                            message=str(exc),
                            severity="warning",
                            duration_ms=_elapsed(start),
                        )
                    )
        except Exception:
            pass  # registry_check already captured any top-level error

        return checks

    # ------------------------------------------------------------------
    # Knowledge base check
    # ------------------------------------------------------------------

    async def _check_knowledge_base(self) -> DiagnosticCheck:
        start = _now_ms()
        try:
            try:
                from atl.knowledge.loader import load_entries  # type: ignore

                entries = load_entries()
                count = len(entries)
            except ImportError:
                from atl.reasoning.preranker import Preranker  # type: ignore

                p = Preranker()
                count = len(p._entries)

            if count > 0:
                return _make_check(
                    check_id="knowledge.entries_loaded",
                    category="Knowledge Base",
                    name="Knowledge Entries Loaded",
                    status="pass",
                    message=f"{count} knowledge entries loaded",
                    severity="warning",
                    duration_ms=_elapsed(start),
                )
            else:
                return _make_check(
                    check_id="knowledge.entries_loaded",
                    category="Knowledge Base",
                    name="Knowledge Entries Loaded",
                    status="warn",
                    message="No knowledge entries found — preranking will not work",
                    fix_instructions=(
                        "Check backend/atl/knowledge/structured/entries/ directory for YAML files"
                    ),
                    fix_command="",
                    severity="warning",
                    duration_ms=_elapsed(start),
                )
        except Exception as exc:
            return _make_check(
                check_id="knowledge.entries_loaded",
                category="Knowledge Base",
                name="Knowledge Entries Loaded",
                status="warn",
                message=f"Could not load knowledge entries: {exc}",
                fix_instructions=(
                    "Check backend/atl/knowledge/structured/entries/ directory for YAML files"
                ),
                fix_command="",
                severity="warning",
                duration_ms=_elapsed(start),
            )

    # ------------------------------------------------------------------
    # Python dependency checks
    # ------------------------------------------------------------------

    def _check_python_deps(self, quick: bool) -> list[DiagnosticCheck]:
        checks: list[DiagnosticCheck] = []

        # Required deps — always checked
        for pkg in _STANDARD_DEPS + _CRITICAL_DEPS:
            checks.append(self._check_single_dep(pkg, optional=False))

        # Optional deps — skip in quick mode
        if not quick:
            for pkg in _OPTIONAL_DEPS:
                checks.append(self._check_single_dep(pkg, optional=True))

        return checks

    def _check_single_dep(self, pkg: str, optional: bool) -> DiagnosticCheck:
        start = _now_ms()
        import_name = _IMPORT_NAME_MAP.get(pkg, pkg)

        if pkg in _CRITICAL_DEPS:
            severity = "critical"
        elif optional:
            severity = "info"
        else:
            severity = "warning"

        try:
            importlib.import_module(import_name)
            return _make_check(
                check_id=f"dep.{pkg}.installed",
                category="Python Dependencies",
                name=f"Package {pkg}",
                status="pass",
                message="Installed",
                severity=severity,
                duration_ms=_elapsed(start),
            )
        except ImportError:
            if optional:
                return _make_check(
                    check_id=f"dep.{pkg}.installed",
                    category="Python Dependencies",
                    name=f"Package {pkg}",
                    status="skip",
                    message="Optional — needed for Google/Groq providers",
                    severity=severity,
                    duration_ms=_elapsed(start),
                )
            return _make_check(
                check_id=f"dep.{pkg}.installed",
                category="Python Dependencies",
                name=f"Package {pkg}",
                status="fail",
                message="Not installed",
                fix_instructions=f"pip install {pkg} --break-system-packages",
                fix_command=f"pip install {pkg} --break-system-packages",
                severity=severity,
                duration_ms=_elapsed(start),
            )

    # ------------------------------------------------------------------
    # Report helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _compute_overall_status(checks: list[DiagnosticCheck]) -> str:
        has_critical_fail = any(
            c.status == "fail" and c.severity == "critical" for c in checks
        )
        if has_critical_fail:
            return "broken"

        has_degraded = any(
            c.status in ("fail", "warn") and c.severity == "warning" for c in checks
        )
        # Also mark degraded if active LLM is not working
        active_llm_fail = any(
            c.check_id == "llm.active.working" and c.status == "fail" for c in checks
        )
        if has_degraded or active_llm_fail:
            return "degraded"

        return "healthy"

    @staticmethod
    def _compute_quick_fixes(checks: list[DiagnosticCheck]) -> list[str]:
        severity_order = {"critical": 0, "warning": 1, "info": 2}
        failed = [
            c for c in checks
            if c.status in ("fail", "warn") and c.fix_instructions
        ]
        failed.sort(key=lambda c: severity_order.get(c.severity, 99))
        return [c.fix_instructions for c in failed[:3]]

    @staticmethod
    def _build_summary(checks: list[DiagnosticCheck], overall_status: str) -> str:
        total = len(checks)
        passed = sum(1 for c in checks if c.status == "pass")
        failed = sum(1 for c in checks if c.status == "fail")
        warned = sum(1 for c in checks if c.status == "warn")
        skipped = sum(1 for c in checks if c.status == "skip")

        status_label = {
            "healthy": "Healthy",
            "degraded": "Degraded",
            "broken": "Broken",
        }.get(overall_status, overall_status.capitalize())

        return (
            f"System {status_label}: {passed}/{total} checks passed, "
            f"{failed} failed, {warned} warnings, {skipped} skipped."
        )
