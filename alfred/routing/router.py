"""Model router: selects and invokes the best model for a given capability."""

from __future__ import annotations

import asyncio
import logging
import os
import random
import time
from dataclasses import dataclass
from typing import Any, AsyncGenerator, Dict, List, Optional, Union

from alfred.config.router_config import RouterConfig, get_router_config
from alfred.routing.capabilities import Capability, ModelSpec, get_best_model, get_models_for_capability
from alfred.routing.classifier import classify_intent, get_primary_capability

logger = logging.getLogger(__name__)


@dataclass
class RouteResult:
    """Result of a routing decision."""
    capability: Capability
    model_spec: ModelSpec
    confidence: float
    reasoning: str
    alternatives: List[ModelSpec]


@dataclass
class ModelResponse:
    """Unified response from any model provider."""
    text: str
    provider: str
    model_id: str
    usage: Optional[Dict[str, int]] = None
    latency_ms: Optional[int] = None
    cost_usd: Optional[float] = None
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class StreamChunk:
    """A chunk of streaming response."""
    text: str
    is_final: bool = False
    usage: Optional[Dict[str, int]] = None
    cost_usd: Optional[float] = None


class ModelRouter:
    """
    Routes requests to the best available model based on capability.

    Flow:
    1. Classify intent → Capability
    2. Look up models for capability from CAPABILITY_REGISTRY
    3. Filter by available providers
    4. Apply cost/latency preferences
    5. Select best model
    6. Invoke via provider connector
    """

    def __init__(self, config: Optional[RouterConfig] = None):
        self.config = config or get_router_config()
        self._connectors: Dict[str, Any] = {}
        self._initialized = False

    def initialize(self) -> None:
        """Initialize provider connectors lazily."""
        if self._initialized:
            return

        # Import connectors here to avoid circular imports
        from alfred.connectors import (
            AnthropicConnector,
            OpenAIConnector,
            GoogleConnector,
            PerplexityConnector,
            EmailConnector,
        )

        # Initialize based on available providers
        if "anthropic" in self.config.available_providers:
            api_key = os.getenv("ANTHROPIC_API_KEY")
            if api_key:
                self._connectors["anthropic"] = AnthropicConnector(api_key)

        if "openai" in self.config.available_providers:
            api_key = os.getenv("OPENAI_API_KEY")
            if api_key:
                self._connectors["openai"] = OpenAIConnector(api_key)

        if "google" in self.config.available_providers:
            api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
            if api_key:
                self._connectors["google"] = GoogleConnector(api_key)

        if "perplexity" in self.config.available_providers:
            api_key = os.getenv("PERPLEXITY_API_KEY")
            if api_key:
                self._connectors["perplexity"] = PerplexityConnector(api_key)

        if "meta" in self.config.available_providers:
            # Meta AI uses OpenAI-compatible API
            api_key = os.getenv("META_API_KEY") or os.getenv("OPENAI_API_KEY")
            base_url = os.getenv("META_BASE_URL", "https://api.meta.ai/v1")
            if api_key:
                self._connectors["meta"] = OpenAIConnector(api_key, base_url=base_url)

        # Email connector (special - not an LLM)
        if self.config.email_enabled:
            self._connectors["email"] = EmailConnector(
                user=self.config.gmail_user,
                app_password=self.config.gmail_app_password,
                imap_server=self.config.imap_server,
                imap_port=self.config.imap_port,
                smtp_server=self.config.smtp_server,
                smtp_port=self.config.smtp_port,
            )

        self._initialized = True

    def route(self, text: str, capability: Optional[Capability] = None) -> RouteResult:
        """
        Determine the best model for a request.

        Args:
            text: User input text
            capability: Optional explicit capability (overrides classification)

        Returns:
            RouteResult with selected model and reasoning
        """
        # Step 1: Classify intent if not provided
        if capability is None:
            results = classify_intent(text, top_k=3)
            capability = results[0][0]
            confidence = results[0][1]
            reasoning = f"Classified as {capability.value} (confidence: {confidence:.2f})"
            alternatives = [Capability(c) for c, _ in results[1:]]
        else:
            confidence = 1.0
            reasoning = f"Explicit capability: {capability.value}"
            alternatives = []

        # Step 2: Get candidate models
        candidates = get_models_for_capability(capability)
        if not candidates:
            # Fallback to default
            if self.config.fallback_to_default:
                from alfred.routing.capabilities import ModelSpec
                fallback = ModelSpec(
                    provider=self.config.default_provider,
                    model_id=self.config.default_model,
                    capabilities=[capability],
                    max_tokens=200000,
                    cost_per_1k_input=0.80,
                    cost_per_1k_output=4.00,
                    latency_tier="fast",
                )
                return RouteResult(
                    capability=capability,
                    model_spec=fallback,
                    confidence=0.5,
                    reasoning=f"No models for {capability.value}, using fallback",
                    alternatives=[],
                )
            raise ValueError(f"No models registered for capability: {capability.value}")

        # Step 3: Filter by available providers
        available = [m for m in candidates if m.provider in self.config.available_providers]
        if not available:
            available = candidates  # Use all if none match (will fail at invoke time with clear error)

        # Step 4: Apply preferences
        selected = self._apply_preferences(available, capability)

        # Step 5: Build alternative list (other viable models)
        alt_models = [m for m in available if m != selected][:3]

        return RouteResult(
            capability=capability,
            model_spec=selected,
            confidence=confidence,
            reasoning=reasoning,
            alternatives=alt_models,
        )

    def _apply_preferences(self, models: List[ModelSpec], capability: Capability) -> ModelSpec:
        """Apply cost, latency, and streaming preferences to select best model."""
        if not models:
            raise ValueError("No models available")

        # If only one model, return it
        if len(models) == 1:
            return models[0]

        # Filter by streaming preference
        if self.config.prefer_streaming:
            streaming_models = [m for m in models if m.supports_streaming]
            if streaming_models:
                models = streaming_models

        # Filter by latency preference
        if self.config.latency_preference != "auto":
            latency_models = [m for m in models if m.latency_tier == self.config.latency_preference]
            if latency_models:
                models = latency_models

        # Filter by cost preference
        if self.config.prefer_cheaper:
            # Sort by combined cost (input + output)
            models.sort(key=lambda m: m.cost_per_1k_input + m.cost_per_1k_output)
        else:
            # Default: keep registry order (best first)
            pass

        # Apply max cost filter
        affordable = [
            m for m in models
            if (m.cost_per_1k_input + m.cost_per_1k_output) / 1000 * 4000 <= self.config.max_cost_per_request
        ]
        if affordable:
            models = affordable

        return models[0]

    async def invoke(
        self,
        text: str,
        capability: Optional[Capability] = None,
        stream: bool = False,
        **kwargs,
    ) -> Union[ModelResponse, AsyncGenerator[StreamChunk, None]]:
        """
        Route and invoke the best model for the request.

        Args:
            text: User input
            capability: Optional explicit capability
            stream: Whether to stream the response
            **kwargs: Additional arguments passed to connector

        Returns:
            ModelResponse (if stream=False) or AsyncGenerator of StreamChunk
        """
        self.initialize()

        route_result = self.route(text, capability)

        if self.config.debug:
            logger.info(f"Router: {route_result.reasoning} → {route_result.model_spec.provider}/{route_result.model_spec.model_id}")

        connector = self._connectors.get(route_result.model_spec.provider)
        if not connector:
            # Try to initialize fallback
            if self.config.fallback_to_default:
                fallback_provider = self.config.default_provider
                fallback_model = self.config.default_model
                connector = self._connectors.get(fallback_provider)
                if connector:
                    logger.warning(f"Provider {route_result.model_spec.provider} unavailable, falling back to {fallback_provider}")

        if not connector:
            raise RuntimeError(
                f"No connector available for provider: {route_result.model_spec.provider}. "
                f"Available: {list(self._connectors.keys())}"
            )

        # Invoke the connector
        start_time = time.time()
        try:
            if stream:
                return self._invoke_streaming(connector, route_result, text, start_time, **kwargs)
            else:
                return await self._invoke_sync(connector, route_result, text, start_time, **kwargs)
        except Exception as e:
            logger.error(f"Model invocation failed: {e}")
            if self.config.fallback_to_default and route_result.model_spec.provider != self.config.default_provider:
                # Try fallback
                fallback_connector = self._connectors.get(self.config.default_provider)
                if fallback_connector:
                    logger.info(f"Trying fallback provider: {self.config.default_provider}")
                    if stream:
                        return self._invoke_streaming(fallback_connector, route_result, text, start_time, **kwargs)
                    else:
                        return await self._invoke_sync(fallback_connector, route_result, text, start_time, **kwargs)
            raise

    async def _invoke_sync(
        self,
        connector: Any,
        route_result: RouteResult,
        text: str,
        start_time: float,
        **kwargs,
    ) -> ModelResponse:
        """Invoke connector synchronously."""
        response = await connector.generate(
            text,
            model=route_result.model_spec.model_id,
            **kwargs,
        )
        latency_ms = int((time.time() - start_time) * 1000)

        # Calculate cost
        cost = None
        if response.usage:
            input_tokens = response.usage.get("input_tokens", 0)
            output_tokens = response.usage.get("output_tokens", 0)
            cost = (
                input_tokens / 1000 * route_result.model_spec.cost_per_1k_input +
                output_tokens / 1000 * route_result.model_spec.cost_per_1k_output
            )

        return ModelResponse(
            text=response.text,
            provider=route_result.model_spec.provider,
            model_id=route_result.model_spec.model_id,
            usage=response.usage,
            latency_ms=latency_ms,
            cost_usd=cost,
            metadata={"capability": route_result.capability.value, "confidence": route_result.confidence},
        )

    async def _invoke_streaming(
        self,
        connector: Any,
        route_result: RouteResult,
        text: str,
        start_time: float,
        **kwargs,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Invoke connector with streaming."""
        total_usage = {"input_tokens": 0, "output_tokens": 0}
        first_chunk = True

        async for chunk in connector.stream(
            text,
            model=route_result.model_spec.model_id,
            **kwargs,
        ):
            if first_chunk:
                # First chunk may have input tokens
                if chunk.usage:
                    total_usage["input_tokens"] = chunk.usage.get("input_tokens", 0)
                first_chunk = False

            if chunk.usage:
                total_usage["output_tokens"] = chunk.usage.get("output_tokens", 0)

            yield StreamChunk(
                text=chunk.text,
                is_final=chunk.is_final,
                usage=total_usage.copy() if chunk.is_final else None,
                cost_usd=self._calculate_cost(route_result, total_usage) if chunk.is_final else None,
            )

    def _calculate_cost(self, route_result: RouteResult, usage: Dict[str, int]) -> float:
        """Calculate cost from usage."""
        input_tokens = usage.get("input_tokens", 0)
        output_tokens = usage.get("output_tokens", 0)
        return (
            input_tokens / 1000 * route_result.model_spec.cost_per_1k_input +
            output_tokens / 1000 * route_result.model_spec.cost_per_1k_output
        )

    async def invoke_email(
        self,
        action: str,
        **kwargs,
    ) -> ModelResponse:
        """
        Invoke email connector for email-specific actions.

        Args:
            action: One of "read", "write", "send", "triage", "process"
            **kwargs: Action-specific parameters

        Returns:
            ModelResponse with email operation result
        """
        self.initialize()

        connector = self._connectors.get("email")
        if not connector:
            raise RuntimeError("Email connector not initialized. Check ALFRED_EMAIL_ENABLED and Gmail credentials.")

        start_time = time.time()
        try:
            if action == "read":
                result = await connector.read_emails(**kwargs)
            elif action == "write":
                result = await connector.write_email(**kwargs)
            elif action == "send":
                result = await connector.send_email(**kwargs)
            elif action == "triage":
                result = await connector.triage_emails(**kwargs)
            elif action == "process":
                result = await connector.process_emails(**kwargs)
            else:
                raise ValueError(f"Unknown email action: {action}")

            latency_ms = int((time.time() - start_time) * 1000)

            return ModelResponse(
                text=result.get("text", ""),
                provider="email",
                model_id="gmail",
                usage=None,
                latency_ms=latency_ms,
                cost_usd=0.0,
                metadata={"action": action, **result.get("metadata", {})},
            )
        except Exception as e:
            logger.error(f"Email action failed: {e}")
            raise

    def get_available_models(self) -> Dict[str, List[str]]:
        """Get available models grouped by provider."""
        self.initialize()
        result = {}
        for provider, connector in self._connectors.items():
            if hasattr(connector, "list_models"):
                result[provider] = connector.list_models()
            else:
                result[provider] = ["unknown"]
        return result

    def health_check(self) -> Dict[str, bool]:
        """Check health of all connectors."""
        self.initialize()
        result = {}
        for provider, connector in self._connectors.items():
            try:
                if hasattr(connector, "health_check"):
                    result[provider] = connector.health_check()
                else:
                    result[provider] = True
            except Exception:
                result[provider] = False
        return result


# Global router instance
_router: Optional[ModelRouter] = None


def get_router() -> ModelRouter:
    """Get the global router instance."""
    global _router
    if _router is None:
        _router = ModelRouter()
    return _router


def reset_router() -> None:
    """Reset the global router (useful for testing)."""
    global _router
    _router = None