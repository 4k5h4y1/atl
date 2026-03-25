"""Module registry — manages the enabled/disabled state of every pipeline module."""
from __future__ import annotations

import json
import pathlib
import structlog

from atl.modules.base import BaseModule, ModuleInfo

logger = structlog.get_logger(__name__)

# Pipeline config is persisted next to the backend package root so it survives container restarts.
# Path: atl/modules/registry.py → ../.. → backend root → pipeline_config.json
_CONFIG_PATH = pathlib.Path(__file__).resolve().parent.parent.parent / "pipeline_config.json"

# Default pipeline execution order (dependencies determine grouping, not just sequence)
_DEFAULT_PIPELINE_ORDER = [
    "log_detector",
    "input_classifier",
    "triage_extractor",
    "segmenter",
    "metadata_extractor",
    "parser_dispatcher",
    "preranker",
    "evidence_gap",
    "llm_synthesizer",
    "output_validator",
    "question_engine",
]

# Modules that cannot be disabled
_REQUIRED_MODULES = {"output_validator"}

# Built-in presets
PRESETS: dict[str, dict[str, bool]] = {
    "full_pipeline": {m: True for m in _DEFAULT_PIPELINE_ORDER},
    "parse_only": {
        "log_detector": True,
        "input_classifier": True,
        "triage_extractor": True,
        "segmenter": True,
        "metadata_extractor": True,
        "parser_dispatcher": True,
        "preranker": False,
        "evidence_gap": False,
        "llm_synthesizer": False,
        "output_validator": True,
        "question_engine": True,
    },
    "direct_to_llm": {m: False for m in _DEFAULT_PIPELINE_ORDER},
}


class ModuleRegistry:
    """
    Manages all pipeline modules and their enabled/disabled state.

    This is the equivalent of the Check Point policy — it defines which blades
    are active and in what order they run. Toggle a module off and the data
    bypasses it entirely, flowing to the next enabled stage.
    """

    def __init__(self) -> None:
        self._modules: dict[str, BaseModule] = {}
        self._enabled: dict[str, bool] = {}
        self._register_defaults()
        self._load_config()

    def _load_config(self) -> None:
        """Load persisted enabled/disabled state from pipeline_config.json, if it exists."""
        try:
            if _CONFIG_PATH.exists():
                data = json.loads(_CONFIG_PATH.read_text())
                for module_id, enabled in data.items():
                    if module_id in self._modules and module_id not in _REQUIRED_MODULES:
                        self._enabled[module_id] = bool(enabled)
                logger.info("module_registry.config_loaded", path=str(_CONFIG_PATH))
        except Exception as exc:  # noqa: BLE001
            logger.warning("module_registry.config_load_failed", error=str(exc))

    def _save_config(self) -> None:
        """Persist current enabled/disabled state to pipeline_config.json."""
        try:
            _CONFIG_PATH.write_text(json.dumps(self._enabled, indent=2))
        except Exception as exc:  # noqa: BLE001
            logger.warning("module_registry.config_save_failed", error=str(exc))

    def _register_defaults(self) -> None:
        """Register all built-in pipeline modules."""
        from atl.modules.implementations import (
            EvidenceGapModule,
            InputClassifierModule,
            LogDetectorModule,
            LLMSynthesizerModule,
            MetadataExtractorModule,
            OutputValidatorModule,
            ParserDispatcherModule,
            PrerankerModule,
            QuestionEngineModule,
            SegmenterModule,
            TriageExtractorModule,
        )
        default_modules = [
            LogDetectorModule(),
            InputClassifierModule(),
            TriageExtractorModule(),
            SegmenterModule(),
            MetadataExtractorModule(),
            ParserDispatcherModule(),
            PrerankerModule(),
            EvidenceGapModule(),
            LLMSynthesizerModule(),
            OutputValidatorModule(),
            QuestionEngineModule(),
        ]
        for mod in default_modules:
            try:
                self.register(mod)
            except Exception as exc:  # noqa: BLE001
                logger.warning("module_registry.register_failed",
                               module=mod.get_info().module_id, error=str(exc))

    def register(self, module: BaseModule) -> None:
        info = module.get_info()
        self._modules[info.module_id] = module
        self._enabled[info.module_id] = info.enabled

    def enable(self, module_id: str) -> None:
        if module_id not in self._modules:
            raise ValueError(f"Unknown module: {module_id}")
        self._enabled[module_id] = True
        logger.info("module_registry.enabled", module=module_id)
        self._save_config()

    def disable(self, module_id: str) -> None:
        if module_id not in self._modules:
            raise ValueError(f"Unknown module: {module_id}")
        if module_id in _REQUIRED_MODULES:
            raise ValueError(f"Module '{module_id}' is required and cannot be disabled")
        self._enabled[module_id] = False
        logger.info("module_registry.disabled", module=module_id)
        self._save_config()

    def toggle(self, module_id: str, enabled: bool) -> None:
        if enabled:
            self.enable(module_id)
        else:
            self.disable(module_id)

    def is_enabled(self, module_id: str) -> bool:
        return self._enabled.get(module_id, True)

    def get_module(self, module_id: str) -> BaseModule:
        module = self._modules.get(module_id)
        if module is None:
            raise ValueError(f"Unknown module: {module_id}")
        return module

    def list_modules(self) -> list[ModuleInfo]:
        """Return info for all registered modules with current enabled state."""
        result = []
        for module_id in _DEFAULT_PIPELINE_ORDER:
            module = self._modules.get(module_id)
            if module:
                info = module.get_info()
                info.enabled = self._enabled.get(module_id, True)
                info.is_required = module_id in _REQUIRED_MODULES
                result.append(info)
        return result

    def get_pipeline_order(self) -> list[str]:
        """Return module IDs in execution order."""
        return [m for m in _DEFAULT_PIPELINE_ORDER if m in self._modules]

    def apply_preset(self, preset_name: str) -> None:
        """Apply a named preset configuration."""
        preset = PRESETS.get(preset_name)
        if preset is None:
            raise ValueError(f"Unknown preset: {preset_name}. Available: {list(PRESETS)}")
        for module_id, enabled in preset.items():
            if module_id in self._modules:
                try:
                    self.toggle(module_id, enabled)
                except ValueError:
                    pass  # Skip required modules
        logger.info("module_registry.preset_applied", preset=preset_name)
        self._save_config()


# Module-level singleton
_module_registry: ModuleRegistry | None = None


def get_module_registry() -> ModuleRegistry:
    """Return the global ModuleRegistry singleton."""
    global _module_registry
    if _module_registry is None:
        _module_registry = ModuleRegistry()
    return _module_registry


def reset_module_registry() -> None:
    """Reset singleton — used in tests."""
    global _module_registry
    _module_registry = None
