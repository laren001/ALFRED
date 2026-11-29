"""Model routing: capability registry, router, and intent classifier."""
from .capabilities import Capability, ModelSpec, CAPABILITY_REGISTRY, get_models_for_capability, get_best_model, list_all_capabilities, list_all_models
from .router import ModelRouter, RouteResult, ModelResponse, StreamChunk, get_router, reset_router
from .classifier import classify_intent, get_primary_capability, is_email_related, is_briefing_related

__all__ = [
    "Capability",
    "ModelSpec",
    "CAPABILITY_REGISTRY",
    "get_models_for_capability",
    "get_best_model",
    "list_all_capabilities",
    "list_all_models",
    "ModelRouter",
    "RouteResult",
    "ModelResponse",
    "StreamChunk",
    "get_router",
    "reset_router",
    "classify_intent",
    "get_primary_capability",
    "is_email_related",
    "is_briefing_related",
]