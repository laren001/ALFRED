"""Capability registry: defines what each model can do and their specs."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Dict, List


class Capability(Enum):
    """Core capabilities that models can provide."""

    # Core LLM capabilities
    PLANNING = "planning"
    CODING = "coding"
    DEBUGGING = "debugging"
    CONVERSATION = "conversation"
    IMAGE_GENERATION = "image_generation"
    VIDEO_GENERATION = "video_generation"
    WEB_RESEARCH = "web_research"
    FAST_CHAT = "fast_chat"
    LONG_CONTEXT = "long_context"
    STRUCTURED_OUTPUT = "structured_output"

    # Email & Communication
    EMAIL_READ = "email_read"
    EMAIL_WRITE = "email_write"
    EMAIL_PROCESS = "email_process"
    EMAIL_TRIAGE = "email_triage"

    # Proactive Briefings
    SCHEDULED_BRIEFING = "scheduled_briefing"
    RANDOM_BRIEFING = "random_briefing"
    DAILY_DIGEST = "daily_digest"
    CONTEXTUAL_NUDGE = "contextual_nudge"


@dataclass(frozen=True)
class ModelSpec:
    """Specification for a model including its capabilities and costs."""
    provider: str
    model_id: str
    capabilities: List[Capability]
    max_tokens: int
    cost_per_1k_input: float
    cost_per_1k_output: float
    latency_tier: str  # "fast", "medium", "slow"
    supports_streaming: bool = True


# Registry: capability → list of models sorted by preference (best first)
# Format: Capability -> [ModelSpec(provider, model_id, capabilities, max_tokens, cost_in, cost_out, latency, streaming)]
CAPABILITY_REGISTRY: Dict[Capability, List[ModelSpec]] = {
    # Core LLM capabilities
    Capability.PLANNING: [
        ModelSpec("anthropic", "claude-opus-4-20250514", [Capability.PLANNING, Capability.CODING], 200000, 15.00, 75.00, "slow", True),
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.PLANNING, Capability.CODING], 200000, 3.00, 15.00, "medium", True),
    ],
    Capability.CODING: [
        ModelSpec("anthropic", "claude-opus-4-20250514", [Capability.CODING, Capability.DEBUGGING], 200000, 15.00, 75.00, "slow", True),
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.CODING, Capability.DEBUGGING], 200000, 3.00, 15.00, "medium", True),
    ],
    Capability.DEBUGGING: [
        ModelSpec("anthropic", "claude-opus-4-20250514", [Capability.DEBUGGING], 200000, 15.00, 75.00, "slow", True),
    ],
    Capability.CONVERSATION: [
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.CONVERSATION, Capability.FAST_CHAT], 200000, 0.80, 4.00, "fast", True),
        ModelSpec("meta", "llama-3.1-405b", [Capability.CONVERSATION], 128000, 2.70, 2.70, "medium", True),
    ],
    Capability.IMAGE_GENERATION: [
        ModelSpec("openai", "gpt-image-1", [Capability.IMAGE_GENERATION], 0, 0.04, 0.04, "medium", False),
        ModelSpec("openai", "dall-e-3", [Capability.IMAGE_GENERATION], 0, 0.04, 0.08, "slow", False),
    ],
    Capability.VIDEO_GENERATION: [
        ModelSpec("google", "veo-2", [Capability.VIDEO_GENERATION], 0, 0.50, 0.50, "slow", False),
    ],
    Capability.WEB_RESEARCH: [
        ModelSpec("perplexity", "sonar-pro", [Capability.WEB_RESEARCH, Capability.LONG_CONTEXT], 200000, 5.00, 15.00, "medium", True),
    ],
    Capability.FAST_CHAT: [
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.FAST_CHAT], 200000, 0.80, 4.00, "fast", True),
    ],
    Capability.LONG_CONTEXT: [
        ModelSpec("anthropic", "claude-opus-4-20250514", [Capability.LONG_CONTEXT], 200000, 15.00, 75.00, "slow", True),
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.LONG_CONTEXT], 200000, 3.00, 15.00, "medium", True),
        ModelSpec("perplexity", "sonar-pro", [Capability.LONG_CONTEXT, Capability.WEB_RESEARCH], 200000, 5.00, 15.00, "medium", True),
    ],
    Capability.STRUCTURED_OUTPUT: [
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.STRUCTURED_OUTPUT], 200000, 3.00, 15.00, "medium", True),
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.STRUCTURED_OUTPUT], 200000, 0.80, 4.00, "fast", True),
    ],

    # Email & Communication
    Capability.EMAIL_READ: [
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.EMAIL_READ, Capability.EMAIL_TRIAGE], 200000, 3.00, 15.00, "medium", True),
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.EMAIL_READ], 200000, 0.80, 4.00, "fast", True),
    ],
    Capability.EMAIL_WRITE: [
        ModelSpec("anthropic", "claude-opus-4-20250514", [Capability.EMAIL_WRITE, Capability.EMAIL_PROCESS], 200000, 15.00, 75.00, "slow", True),
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.EMAIL_WRITE], 200000, 3.00, 15.00, "medium", True),
    ],
    Capability.EMAIL_PROCESS: [
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.EMAIL_PROCESS, Capability.EMAIL_TRIAGE], 200000, 3.00, 15.00, "medium", True),
    ],
    Capability.EMAIL_TRIAGE: [
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.EMAIL_TRIAGE], 200000, 0.80, 4.00, "fast", True),
    ],

    # Proactive Briefings
    Capability.SCHEDULED_BRIEFING: [
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.SCHEDULED_BRIEFING, Capability.DAILY_DIGEST], 200000, 3.00, 15.00, "medium", True),
    ],
    Capability.RANDOM_BRIEFING: [
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.RANDOM_BRIEFING, Capability.CONTEXTUAL_NUDGE], 200000, 0.80, 4.00, "fast", True),
    ],
    Capability.DAILY_DIGEST: [
        ModelSpec("anthropic", "claude-sonnet-4-20250514", [Capability.DAILY_DIGEST, Capability.PLANNING], 200000, 3.00, 15.00, "medium", True),
    ],
    Capability.CONTEXTUAL_NUDGE: [
        ModelSpec("anthropic", "claude-haiku-3-5-20241022", [Capability.CONTEXTUAL_NUDGE, Capability.FAST_CHAT], 200000, 0.80, 4.00, "fast", True),
    ],
}


def get_models_for_capability(capability: Capability) -> List[ModelSpec]:
    """Get all models registered for a capability, sorted by preference."""
    return CAPABILITY_REGISTRY.get(capability, [])


def get_best_model(capability: Capability, available_providers: List[str] = None) -> ModelSpec | None:
    """Get the best available model for a capability."""
    models = get_models_for_capability(capability)
    if not models:
        return None
    if available_providers:
        models = [m for m in models if m.provider in available_providers]
    return models[0] if models else None


def list_all_capabilities() -> List[Capability]:
    """List all registered capabilities."""
    return list(CAPABILITY_REGISTRY.keys())


def list_all_models() -> List[ModelSpec]:
    """List all unique model specs across all capabilities."""
    seen = set()
    result = []
    for models in CAPABILITY_REGISTRY.values():
        for m in models:
            key = (m.provider, m.model_id)
            if key not in seen:
                seen.add(key)
                result.append(m)
    return result