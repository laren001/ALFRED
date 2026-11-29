"""Anthropic (Claude) connector."""

from __future__ import annotations

import os
from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from .base import BaseConnector, ModelResponse, StreamChunk


class AnthropicConnector(BaseConnector):
    """Connector for Anthropic's Claude models."""

    BASE_URL = "https://api.anthropic.com/v1"
    DEFAULT_MODEL = "claude-sonnet-4-20250514"

    # Model pricing (per 1K tokens) - update as needed
    PRICING = {
        "claude-opus-4-20250514": {"input": 15.00, "output": 75.00},
        "claude-sonnet-4-20250514": {"input": 3.00, "output": 15.00},
        "claude-haiku-3-5-20241022": {"input": 0.80, "output": 4.00},
        "claude-3-5-sonnet-20241022": {"input": 3.00, "output": 15.00},
        "claude-3-5-haiku-20241022": {"input": 0.80, "output": 4.00},
        "claude-3-opus-20240229": {"input": 15.00, "output": 75.00},
        "claude-3-sonnet-20240229": {"input": 3.00, "output": 15.00},
        "claude-3-haiku-20240307": {"input": 0.25, "output": 1.25},
    }

    def __init__(self, api_key: str, base_url: str = None, **kwargs):
        super().__init__(api_key, **kwargs)
        self.base_url = base_url or self.BASE_URL
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    async def generate(
        self,
        prompt: str,
        model: str = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        system: str = None,
        **kwargs,
    ) -> ModelResponse:
        """Generate a complete response from Claude."""
        model = model or self.DEFAULT_MODEL

        messages = [{"role": "user", "content": prompt}]
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            payload["system"] = system

        response = await self.client.post("/messages", json=payload)
        response.raise_for_status()
        data = response.json()

        text = ""
        for block in data.get("content", []):
            if block.get("type") == "text":
                text += block.get("text", "")

        usage = data.get("usage", {})
        usage_dict = {
            "input_tokens": usage.get("input_tokens", 0),
            "output_tokens": usage.get("output_tokens", 0),
        }

        return ModelResponse(
            text=text,
            usage=usage_dict,
            metadata={"model": model, "stop_reason": data.get("stop_reason")},
        )

    async def stream(
        self,
        prompt: str,
        model: str = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        system: str = None,
        **kwargs,
    ) -> AsyncGenerator[StreamChunk, None]:
        """Stream a response from Claude."""
        model = model or self.DEFAULT_MODEL

        messages = [{"role": "user", "content": prompt}]
        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True,
        }
        if system:
            payload["system"] = system

        async with self.client.stream("POST", "/messages", json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line or not line.startswith("data: "):
                    continue

                data_str = line[6:]  # Remove "data: "
                if data_str == "[DONE]":
                    yield StreamChunk(text="", is_final=True)
                    break

                try:
                    import json
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                event_type = data.get("type")
                if event_type == "content_block_delta":
                    delta = data.get("delta", {})
                    if delta.get("type") == "text_delta":
                        yield StreamChunk(text=delta.get("text", ""), is_final=False)
                elif event_type == "message_stop":
                    usage = data.get("usage", {})
                    yield StreamChunk(
                        text="",
                        is_final=True,
                        usage={
                            "input_tokens": usage.get("input_tokens", 0),
                            "output_tokens": usage.get("output_tokens", 0),
                        },
                    )

    def list_models(self) -> List[str]:
        """List available Claude models."""
        return list(self.PRICING.keys())

    def health_check(self) -> bool:
        """Check if Anthropic API is reachable."""
        try:
            import asyncio
            # Simple sync check
            import httpx as sync_httpx
            with sync_httpx.Client(
                base_url=self.base_url,
                headers={"x-api-key": self.api_key, "anthropic-version": "2023-06-01"},
                timeout=5.0,
            ) as client:
                resp = client.get("/models")
                return resp.status_code == 200
        except Exception:
            return False

    def estimate_cost(self, prompt: str, model: str = None, max_output_tokens: int = 1000) -> float:
        """Estimate cost in USD."""
        model = model or self.DEFAULT_MODEL
        pricing = self.PRICING.get(model, {"input": 3.00, "output": 15.00})
        # Rough estimate: 1 token ≈ 4 chars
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