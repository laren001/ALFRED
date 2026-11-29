"""OpenAI and compatible connector (OpenAI, Meta AI, etc.)."""

from __future__ import annotations

from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from .base import BaseConnector, ModelResponse, StreamChunk


class OpenAIConnector(BaseConnector):
    """Connector for OpenAI-compatible APIs (OpenAI, Meta AI, etc.)."""

    DEFAULT_BASE_URL = "https://api.openai.com/v1"
    DEFAULT_MODEL = "gpt-4o-mini"

    # Model pricing (per 1K tokens) - update as needed
    PRICING = {
        "gpt-4o": {"input": 2.50, "output": 10.00},
        "gpt-4o-mini": {"input": 0.15, "output": 0.60},
        "gpt-4-turbo": {"input": 10.00, "output": 30.00},
        "gpt-4": {"input": 30.00, "output": 60.00},
        "gpt-3.5-turbo": {"input": 0.50, "output": 1.50},
        "gpt-image-1": {"input": 0.04, "output": 0.04},  # per image
        "dall-e-3": {"input": 0.04, "output": 0.08},  # per image
        # Meta AI (Llama) - approximate pricing
        "llama-3.1-405b": {"input": 2.70, "output": 2.70},
        "llama-3.1-70b": {"input": 0.80, "output": 0.80},
        "llama-3.1-8b": {"input": 0.10, "output": 0.10},
    }

    def __init__(self, api_key: str, base_url: str = None, **kwargs):
        super().__init__(api_key, **kwargs)
        self.base_url = base_url or self.DEFAULT_BASE_URL
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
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
        """Generate a complete response from OpenAI-compatible API."""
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
        }

        # Handle image generation models
        if model in ("gpt-image-1", "dall-e-3"):
            return await self._generate_image(prompt, model, **kwargs)

        response = await self.client.post("/chat/completions", json=payload)
        response.raise_for_status()
        data = response.json()

        choice = data.get("choices", [{}])[0]
        text = choice.get("message", {}).get("content", "")

        usage = data.get("usage", {})
        usage_dict = {
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
        }

        return ModelResponse(
            text=text,
            usage=usage_dict,
            metadata={"model": model, "finish_reason": choice.get("finish_reason")},
        )

    async def _generate_image(
        self,
        prompt: str,
        model: str,
        size: str = "1024x1024",
        quality: str = "standard",
        n: int = 1,
        **kwargs,
    ) -> ModelResponse:
        """Generate image using DALL-E or gpt-image-1."""
        payload = {
            "model": model,
            "prompt": prompt,
            "size": size,
            "quality": quality,
            "n": n,
        }
        if model == "gpt-image-1":
            payload["quality"] = quality

        response = await self.client.post("/images/generations", json=payload)
        response.raise_for_status()
        data = response.json()

        urls = [item.get("url") for item in data.get("data", [])]
        text = "\n".join(urls) if urls else "No image generated"

        # Estimate usage for cost calculation
        usage_dict = {"input_tokens": 1, "output_tokens": n}

        return ModelResponse(
            text=text,
            usage=usage_dict,
            metadata={"model": model, "urls": urls, "size": size},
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
        """Stream a response from OpenAI-compatible API."""
        model = model or self.DEFAULT_MODEL

        # Image models don't stream
        if model in ("gpt-image-1", "dall-e-3"):
            response = await self.generate(prompt, model, max_tokens, temperature, system, **kwargs)
            yield StreamChunk(text=response.text, is_final=True, usage=response.usage)
            return

        messages = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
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
                base_url=self.base_url,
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
        pricing = self.PRICING.get(model, {"input": 0.15, "output": 0.60})

        # Image models: cost per image
        if model in ("gpt-image-1", "dall-e-3"):
            return pricing.get("output", 0.04)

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