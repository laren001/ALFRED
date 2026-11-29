"""Google (Gemini) connector."""

from __future__ import annotations

from typing import Any, AsyncGenerator, Dict, List, Optional

import httpx

from .base import BaseConnector, ModelResponse, StreamChunk


class GoogleConnector(BaseConnector):
    """Connector for Google's Gemini models."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
    DEFAULT_MODEL = "gemini-1.5-pro"

    # Model pricing (per 1K tokens) - update as needed
    PRICING = {
        "gemini-1.5-pro": {"input": 1.25, "output": 5.00},
        "gemini-1.5-flash": {"input": 0.075, "output": 0.30},
        "gemini-1.0-pro": {"input": 0.50, "output": 1.50},
        # Video generation (Veo)
        "veo-2": {"input": 0.50, "output": 0.50},  # per second of video
    }

    def __init__(self, api_key: str, **kwargs):
        super().__init__(api_key, **kwargs)
        self.client = httpx.AsyncClient(
            base_url=self.BASE_URL,
            params={"key": self.api_key},
            headers={"Content-Type": "application/json"},
            timeout=httpx.Timeout(60.0, connect=10.0),
        )

    def _get_endpoint(self, model: str) -> str:
        """Get the API endpoint for a model."""
        if model.startswith("veo"):
            return f"/models/{model}:predictLongRunning"
        return f"/models/{model}:generateContent"

    async def generate(
        self,
        prompt: str,
        model: str = None,
        max_tokens: int = 4096,
        temperature: float = 0.7,
        system: str = None,
        **kwargs,
    ) -> ModelResponse:
        """Generate a complete response from Gemini."""
        model = model or self.DEFAULT_MODEL

        # Handle video generation
        if model.startswith("veo"):
            return await self._generate_video(prompt, model, **kwargs)

        contents = []
        if system:
            contents.append({"role": "user", "parts": [{"text": system}]})
            contents.append({"role": "model", "parts": [{"text": "Understood."}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        payload = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature,
            },
        }

        endpoint = self._get_endpoint(model)
        response = await self.client.post(endpoint, json=payload)
        response.raise_for_status()
        data = response.json()

        text = ""
        candidates = data.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            for part in parts:
                if "text" in part:
                    text += part["text"]

        usage = data.get("usageMetadata", {})
        usage_dict = {
            "input_tokens": usage.get("promptTokenCount", 0),
            "output_tokens": usage.get("candidatesTokenCount", 0),
        }

        return ModelResponse(
            text=text,
            usage=usage_dict,
            metadata={"model": model, "finish_reason": candidates[0].get("finishReason") if candidates else None},
        )

    async def _generate_video(
        self,
        prompt: str,
        model: str,
        duration_seconds: int = 8,
        aspect_ratio: str = "16:9",
        **kwargs,
    ) -> ModelResponse:
        """Generate video using Veo."""
        payload = {
            "instances": [{
                "prompt": prompt,
                "durationSeconds": duration_seconds,
                "aspectRatio": aspect_ratio,
            }],
            "parameters": {},
        }

        endpoint = self._get_endpoint(model)
        response = await self.client.post(endpoint, json=payload)
        response.raise_for_status()
        data = response.json()

        # Veo returns an operation name for long-running operations
        operation_name = data.get("name", "")
        text = f"Video generation started. Operation: {operation_name}"

        usage_dict = {"input_tokens": 1, "output_tokens": duration_seconds}

        return ModelResponse(
            text=text,
            usage=usage_dict,
            metadata={"model": model, "operation": operation_name, "duration": duration_seconds},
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
        """Stream a response from Gemini."""
        model = model or self.DEFAULT_MODEL

        # Video models don't stream in the traditional sense
        if model.startswith("veo"):
            response = await self.generate(prompt, model, max_tokens, temperature, system, **kwargs)
            yield StreamChunk(text=response.text, is_final=True, usage=response.usage)
            return

        contents = []
        if system:
            contents.append({"role": "user", "parts": [{"text": system}]})
            contents.append({"role": "model", "parts": [{"text": "Understood."}]})
        contents.append({"role": "user", "parts": [{"text": prompt}]})

        payload = {
            "contents": contents,
            "generationConfig": {
                "maxOutputTokens": max_tokens,
                "temperature": temperature,
            },
        }

        endpoint = self._get_endpoint(model).replace(":generateContent", ":streamGenerateContent")
        async with self.client.stream("POST", endpoint, json=payload) as response:
            response.raise_for_status()
            async for line in response.aiter_lines():
                if not line.strip():
                    continue

                try:
                    import json
                    data = json.loads(line)
                except json.JSONDecodeError:
                    continue

                candidates = data.get("candidates", [])
                if not candidates:
                    continue

                parts = candidates[0].get("content", {}).get("parts", [])
                for part in parts:
                    if "text" in part:
                        yield StreamChunk(text=part["text"], is_final=False)

                if candidates[0].get("finishReason"):
                    usage = data.get("usageMetadata", {})
                    yield StreamChunk(
                        text="",
                        is_final=True,
                        usage={
                            "input_tokens": usage.get("promptTokenCount", 0),
                            "output_tokens": usage.get("candidatesTokenCount", 0),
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
                params={"key": self.api_key},
                timeout=5.0,
            ) as client:
                resp = client.get("/models")
                return resp.status_code == 200
        except Exception:
            return False

    def estimate_cost(self, prompt: str, model: str = None, max_output_tokens: int = 1000) -> float:
        """Estimate cost in USD."""
        model = model or self.DEFAULT_MODEL
        pricing = self.PRICING.get(model, {"input": 0.075, "output": 0.30})

        if model.startswith("veo"):
            # Video: cost per second
            return pricing.get("output", 0.50) * max_output_tokens  # max_output_tokens used as duration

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