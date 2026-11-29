"""Perplexity connector for web research."""

from __future__ import annotations

from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from .base import BaseConnector, ModelResponse, StreamChunk


class PerplexityConnector(BaseConnector):
    """Connector for Perplexity's Sonar models."""

    BASE_URL = "https://api.perplexity.ai"
    DEFAULT_MODEL = "sonar-pro"

    # Model pricing (per 1K tokens) - update as needed
    PRICING = {
        "sonar-pro": {"input": 5.00, "output": 15.00},
        "sonar": {"input": 1.00, "output": 1.00},
        "sonar-reasoning-pro": {"input": 5.00, "output": 15.00},
        "sonar-reasoning": {"input": 1.00, "output": 1.00},
    }

    def __init__(self, api_key: str, **kwargs):
        super().__init__(api_key, **kwargs)
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            timeout=httpx.Timeout(120.0, connect=10.0),  # Longer timeout for research
        )

    async def generate(
        self,
        prompt: str,
        model: str = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,  # Lower for factual accuracy
        system: str = None,
        search_recency_filter: str = "month",  # day, week, month, year
        **kwargs,
    ) -> ModelResponse:
        """Generate a complete response with web search."""
        model = model or self.DEFAULT_MODEL

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "search_recency_filter": search_recency_filter,
        }

        response = await self.client.post("/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()

        choice = data.get("choices", [{}])[0]
        text = choice.get("message", {}).get("content", "")

        # Perplexity includes citations
        citations = choice.get("message", {}).get("citations", [])

        usage = data.get("usage", {})
        usage_dict = {
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
        }

        return ModelResponse(
            text=text,
            usage=usage_dict,
            metadata={
                "model": model,
                "finish_reason": choice.get("finish_reason"),
                "citations": citations,
            },
        )

    async def stream(
        self,
        prompt: str,
        model: str = None,
        max_tokens: int = 4096,
        temperature: float = 0.2,
        system: str = None,
        search_recency_filter: str = "month",
        **kwargs,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Stream a response from Perplexity."""
        model = model or self.DEFAULT_MODEL

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "search_recency_filter": search_recency_filter,
            "stream": True,
        }

        async with self.client.stream("POST", "/chat/completions", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue

                data_str = line[6:]
                if data_str == "[DONE]":
                    yield StreamChunk(text="", is_final=True)
                    break

                try:
                    import json
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                choices = data.get("choices", [])
                if not choices:
                    continue

                delta = choices[0].get("delta", {})
                if "content" in delta and delta["content"]:
                    yield StreamChunk(text=delta["content"], is_final=False)

                if choices[0].get("finish_reason"):
                    usage = data.get("usage", {})
                    citations = choices[0].get("message", {}).get("citations", [])
                    yield StreamChunk(
                        text="",
                        is_final=True,
                        usage={
                            "input_tokens": usage.get("prompt_tokens", 0),
                            "output_tokens": usage.get("completion_tokens", 0),
                        },
                    )

    def list_models(self) -> List[str]:
        """List available models."""
        return list(self.PRICING.keys())

    def health_check(self) -> bool:
        """Check if API is reachable."""
        try:
            import httpx as sync_httpx
            with sync_httpx.Client(
                base_url=self.BASE_URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                timeout=5.0,
            ) as client:
                resp = client.get("/models")
                return resp.status_code == 200
        except Exception:
            return False

    def estimate_cost(self, prompt: str, model: str = None, max_output_tokens: int = 1000) -> float:
        """Estimate cost in USD."""
        model = model or self.DEFAULT_MODEL
        pricing = self.PRICING.get(model, {"input": 1.00, "output": 1.00})
        input_tokens = len(prompt) / 4
        cost = (input_tokens / 1000 * pricing["input"]) + (max_output_tokens / 1000 * pricing["output"])
        return round(cost, 4)

    async def close(self):
        """Close the HTTP client."""
        await self.client.aclose()

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        await self.close()