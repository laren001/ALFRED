"""Backward-compatibility shim for alfred.brain imports."""
from .core.brain import (
    MockModel,
    make_model,
    validate,
    _extract_json,
    LLM,
    local_now,
)

__all__ = ["MockModel", "make_model", "validate", "_extract_json", "LLM", "local_now"]