"""Provider connectors: unified interface for all AI providers."""
from .base import BaseConnector, ModelResponse, StreamChunk
from .email import EmailConnector, EmailConfig, EmailMessage

# Optional connectors (require httpx)
try:
    from .anthropic import AnthropicConnector
except ImportError:
    AnthropicConnector = None

try:
    from .openai import OpenAIConnector
except ImportError:
    OpenAIConnector = None

try:
    from .google import GoogleConnector
except ImportError:
    GoogleConnector = None

try:
    from .perplexity import PerplexityConnector
except ImportError:
    PerplexityConnector = None

__all__ = [
    "BaseConnector",
    "ModelResponse",
    "StreamChunk",
    "AnthropicConnector",
    "OpenAIConnector",
    "GoogleConnector",
    "PerplexityConnector",
    "EmailConnector",
    "EmailConfig",
    "EmailMessage",
]