"""Base connector interface for all AI providers."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional


@dataclass
class ModelResponse:
    """Unified response from a model provider."""
    text: str
    usage: Optional[Dict[str, int]] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class StreamChunk:
    """A chunk of streaming response."""
    text: str
    is_final: bool = False
    usage: Optional[Dict[str, int]] = None


class BaseConnector(ABC):
    """Abstract base class for all model provider connectors."""

    def __init__(self, api_key: str, **kwargs):
        self.api_key = api_key
        self.kwargs = kwargs

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        model: str,
        **kwargs,
    ) -> ModelResponse:
        """Generate a complete response from the model."""
        pass

    @abstractmethod
    async def stream(
        self,
        prompt: str,
        model: str,
        **kwargs,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Stream a response from the model."""
        pass

    def list_models(self) -> List[str]:
        """List available models for this provider."""
        return []

    def health_check(self) -> bool:
        """Check if the connector is healthy and can reach the API."""
        return True

    def estimate_cost(self, prompt: str, model: str, max_output_tokens: int = 1000) -> float:
        """Estimate the cost of a request in USD."""
        return 0.0


# Re-export for convenience
__all__ = ["BaseConnector", "ModelResponse", "StreamChunk"]