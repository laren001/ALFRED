"""Alfred: a personal operating system - Autonomous Layer For Routine Execution and Delegation."""
from .config.env import load_env

load_env()

# Public API re-exports for backward compatibility
from .core import Alfred, MockModel, make_model, validate, _extract_json, make_router_model, RouterLLM
from .store import Store
from .config import load_env as _load_env, RouterConfig, get_router_config
from .tts import KokoroTTS, get_tts, reset_tts
from .intake import Intake
from .packs import (
    BRAND,
    OPS,
    RISK_ORDER,
    PUBLIC_OPS,
    RULES,
    brand_violations,
    system_prompt,
)
from .server import main

# New multi-model routing system
from .routing import (
    Capability,
    ModelSpec,
    CAPABILITY_REGISTRY,
    ModelRouter,
    RouteResult,
    ModelResponse,
    StreamChunk,
    get_router,
    classify_intent,
    get_primary_capability,
    is_email_related,
    is_briefing_related,
)
from .connectors import (
    BaseConnector,
    ModelResponse as ConnectorModelResponse,
    StreamChunk as ConnectorStreamChunk,
    AnthropicConnector,
    OpenAIConnector,
    GoogleConnector,
    PerplexityConnector,
    EmailConnector,
    EmailConfig,
    EmailMessage,
)
from .scheduling import (
    BriefingEngine,
    BriefingType,
    BriefingSchedule,
    BriefingContext,
    BriefingResult,
    get_briefing_engine,
    get_nigeria_schedule,
)

__all__ = [
    # Core
    "Alfred",
    "MockModel",
    "make_model",
    "validate",
    "_extract_json",
    "make_router_model",
    "RouterLLM",
    "Store",
    "load_env",
    "RouterConfig",
    "get_router_config",
    "KokoroTTS",
    "get_tts",
    "reset_tts",
    "Intake",
    "BRAND",
    "OPS",
    "RISK_ORDER",
    "PUBLIC_OPS",
    "RULES",
    "brand_violations",
    "system_prompt",
    "main",
    # Routing
    "Capability",
    "ModelSpec",
    "CAPABILITY_REGISTRY",
    "ModelRouter",
    "RouteResult",
    "ModelResponse",
    "StreamChunk",
    "get_router",
    "classify_intent",
    "get_primary_capability",
    "is_email_related",
    "is_briefing_related",
    # Connectors
    "BaseConnector",
    "ConnectorModelResponse",
    "ConnectorStreamChunk",
    "AnthropicConnector",
    "OpenAIConnector",
    "GoogleConnector",
    "PerplexityConnector",
    "EmailConnector",
    "EmailConfig",
    "EmailMessage",
    # Scheduling
    "BriefingEngine",
    "BriefingType",
    "BriefingSchedule",
    "BriefingContext",
    "BriefingResult",
    "get_briefing_engine",
    "get_nigeria_schedule",
]