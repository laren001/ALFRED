"""Alfred's brain: an LLM proposes a structured plan, code validates it and sets the risk.

Provider modes (single-model):
  ALFRED_PROVIDER=mock        -> deterministic MockModel (default, no network)
  ALFRED_PROVIDER=fcc         -> Free Claude Code / NVIDIA NIM at ALFRED_FCC_URL
  ALFRED_PROVIDER=huggingface -> Hugging Face router (legacy)

ALFRED_MOCK=1 always forces MockModel regardless of other settings.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, AsyncGenerator
from datetime import datetime, timedelta, timezone

from ..packs.packs import OPS, RISK_ORDER, brand_violations, system_prompt
from ..config.router_config import get_router_config

SYSTEM = system_prompt()


# --- Custom Exceptions ---

class FCCConnectionError(RuntimeError):
    """Raised when FCC endpoint cannot be reached."""
    pass


class FCCProviderError(RuntimeError):
    """Raised when FCC returns HTTP 4xx/5xx."""
    pass


class FCCResponseError(RuntimeError):
    """Raised when FCC returns invalid/unexpected response."""
    pass


class ConfigurationError(ValueError):
    """Raised when provider configuration is invalid."""
    pass


# --- Helpers ---

def _extract_json(text: str) -> dict[str, Any]:
    """Pull the plan object out of model output, ignoring reasoning text and code fences."""
    if "</think>" in text:  # reasoning models: keep only what follows the thinking
        text = text.rsplit("</think>", 1)[1]
    text = re.sub(r"\(.*?\)", "", text, flags=re.S)
    text = re.sub(r"```(?:json)?", "", text)
    dec, found = json.JSONDecoder(), None
    for m in re.finditer(r"\{", text):
        try:
            obj, _ = dec.raw_decode(text[m.start():])
        except ValueError:
            continue
        if isinstance(obj, dict) and ("steps" in obj or "reply" in obj or "clarify" in obj):
            found = obj  # keep the last valid plan-shaped object
    if found is None:
        raise ValueError("no JSON plan in model output")
    return found


def validate(raw: dict[str, Any], transcript: str = "") -> dict[str, Any]:
    """Keep only allowlisted steps; risk, mode and brand rules come from code (fail closed)."""
    steps, rejected, risk, needs_approval = [], [], "low", False
    for s in raw.get("steps") or []:
        key = (str(s.get("tool", "")), str(s.get("operation", "")))
        if key not in OPS:
            rejected.append(f"{key[0]}.{key[1]}")
            continue
        level, mode, kind, _ = OPS[key]
        params = s.get("params") if isinstance(s.get("params"), dict) else {}
        steps.append({"tool": key[0], "operation": key[1], "mode": mode, "kind": kind, "risk": level, "params": params})
        risk = max(risk, level, key=RISK_ORDER.get)
        needs_approval = needs_approval or mode == "approve"
    if rejected:
        risk = "high"
    violations = brand_violations(transcript, steps)
    if violations:
        steps, risk, needs_approval = [], "low", False
    return {"reply": str(raw.get("reply") or "").strip(), "clarify": raw.get("clarify") or None, "steps": steps,
            "rejected": rejected, "risk": risk, "needs_approval": needs_approval, "violations": violations}


class MockModel:
    """Offline stand-in that returns the same JSON shape a real model must."""

    def __call__(self, transcript: str, history: list[dict]) -> dict[str, Any]:
        t = transcript.lower()
        def step(tool, op, **params): return {"tool": tool, "operation": op, "params": params}
        def has(*w): return any(re.search(x, t) for x in w)
        m = re.search(r"stock (?:for |of )?(.+?)\s+(?:to|=)\s+(\d+)", transcript, re.I)
        if m:
            item, qty = m.group(1).strip(), int(m.group(2))
            return {"reply": f"I'll set the stock for {item} to {qty} once you approve.",
                    "steps": [step("orders", "set_stock", item=item, qty=qty)]}
        if has(r"pre-?\s?order", r"wait-?\s?list"):
            return {"reply": "Drafting that announcement.", "steps": [step("content", "draft_caption")]}
        if has(r"\bbrief", r"morning"):
            return {"reply": "Here is your brief.", "steps": [step("brief", "daily")]}
        if has(r"calendar", r"plan .*posts?", r"content plan"):
            return {"reply": "Planning your posts, one every two days.", "steps": [step("content", "plan_calendar", days=14)]}
        if has(r"competitor", r"trend", r"research"):
            return {"reply": "Starting the research scan.", "steps": [step("research", "competitor_scan"), step("research", "trend_scan")]}
        if has(r"\b(publish|post it)\b"):
            return {"reply": "I'll prepare the post and wait for your approval.", "steps": [step("social", "publish_post")]}
        if has(r"caption"):
            return {"reply": "Drafting captions.", "steps": [step("content", "draft_caption")]}
        if has(r"shoot"):
            return {"reply": "Building the shoot plan.", "steps": [step("content", "shoot_plan")]}
        if has(r"audience", r"followers", r"reach", r"outreach", r"creator"):
            return {"reply": "Building an audience plan.", "steps": [step("audience", "build_plan"), step("outreach", "draft_message")]}
        if has(r"checklist", r"\bdrop\b"):
            return {"reply": "Here is the drop checklist.", "steps": [step("drop", "checklist")]}
        if has(r"revenue", r"profit", r"finance", r"money"):
            return {"reply": "Pulling the numbers.", "steps": [step("finance", "report")]}
        if has(r"\borders?\b"):
            return {"reply": "Here are your orders.", "steps": [step("orders", "list")]}
        return {"reply": "", "clarify": "I can plan posts, run research, build an audience plan, track orders or give your brief. Which one?", "steps": []}


def local_now() -> datetime:
    """Current time in the owner's timezone. Nigeria is UTC+1 all year; override with ALFRED_TZ_OFFSET."""
    return datetime.now(timezone(timedelta(hours=float(os.getenv("ALFRED_TZ_OFFSET", "1")))))


class LLM:
    """
    OpenAI-compatible chat completion client.

    If token is empty/None, Authorization header is omitted entirely.
    """

    def __init__(self, token: str | None, model: str, base_url: str) -> None:
        self.token = token
        self.model = model
        self.url = base_url.rstrip("/") + "/chat/completions"

    def _chat(self, messages: list[dict]) -> str:
        body = json.dumps({"model": self.model, "messages": messages, "temperature": 0, "max_tokens": 700}).encode()
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        req = urllib.request.Request(self.url, body, headers)
        try:
            with urllib.request.urlopen(req, timeout=45) as r:
                resp = json.load(r)
        except urllib.error.HTTPError as e:
            # Don't include response body which might contain sensitive info
            raise FCCProviderError(f"HTTP {e.code}: {e.reason}") from e
        except urllib.error.URLError as e:
            raise FCCConnectionError(f"Cannot connect to {self.url}: {e.reason}") from e

        try:
            return resp["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise FCCResponseError(f"Unexpected response structure: {e}") from e

    def __call__(self, transcript: str, history: list[dict]) -> dict[str, Any]:
        stamp = local_now().strftime("%A %d %B %Y, %H:%M")
        msgs: list[dict] = [{"role": "system", "content": SYSTEM + f" Current date and time: {stamp}. Resolve today, tomorrow and this week from it."}]
        for h in history[-6:]:
            msgs += [{"role": "user", "content": h["transcript"]},
                     {"role": "assistant", "content": json.dumps({"reply": h["reply"], "steps": h["steps"]})}]
        msgs.append({"role": "user", "content": transcript})
        try:
            return _extract_json(self._chat(msgs))
        except (ValueError, KeyError):  # one repair attempt for bad JSON
            msgs.append({"role": "user", "content": "That was not valid JSON. Return only the JSON object."})
            return _extract_json(self._chat(msgs))


def make_model():
    """
    Factory returning (model_instance, label) based on ALFRED_PROVIDER.

    Provider behavior:
    - ALFRED_MOCK=1           -> MockModel (always wins)
    - ALFRED_PROVIDER=mock    -> MockModel
    - ALFRED_PROVIDER=fcc     -> LLM targeting FCC (requires ALFRED_FCC_MODEL)
    - ALFRED_PROVIDER=huggingface -> LLM targeting HF Router (requires HF_TOKEN + HF_MODEL)
    - Unknown provider        -> MockModel with clear label
    """
    # ALFRED_MOCK=1 always forces MockModel
    if os.getenv("ALFRED_MOCK") == "1":
        return MockModel(), "mock (forced by ALFRED_MOCK=1)"

    provider = os.getenv("ALFRED_PROVIDER", "mock").lower()

    if provider == "mock":
        return MockModel(), "mock (explicit)"

    if provider == "fcc":
        model = os.getenv("ALFRED_FCC_MODEL")
        if not model:
            raise ConfigurationError("ALFRED_PROVIDER=fcc requires ALFRED_FCC_MODEL to be set")
        base_url = os.getenv("ALFRED_FCC_URL", "http://127.0.0.1:8082/v1")
        token = os.getenv("ALFRED_FCC_TOKEN") or None  # None = omit Authorization header
        return LLM(token, model, base_url), f"fcc: {model}"

    if provider == "huggingface":
        token = os.getenv("HF_TOKEN") or os.getenv("HUGGINGFACE_HUB_TOKEN")
        model = os.getenv("HF_MODEL")
        if not (token and model):
            raise ConfigurationError("ALFRED_PROVIDER=huggingface requires HF_TOKEN (or HUGGINGFACE_HUB_TOKEN) and HF_MODEL")
        base_url = os.getenv("ALFRED_LLM_URL", "https://router.huggingface.co/v1")
        return LLM(token, model, base_url), f"huggingface: {model}"

    # Unknown provider -> safe fallback with clear label
    return MockModel(), f"mock (unknown provider: {provider})"


class RouterLLM:
    """
    Multi-model router LLM that uses the capability-based routing system.

    This replaces the single-model LLM with intelligent routing to specialized providers:
    - Planning/Coding/Debugging -> Claude (Opus/Sonnet)
    - Conversation/Fast Chat -> Claude Haiku / Meta AI
    - Image Generation -> GPT-Image-1 / DALL-E 3
    - Video Generation -> Google Veo
    - Web Research -> Perplexity Sonar
    - Email -> Gmail IMAP/SMTP + Claude for processing
    - Briefings -> Scheduled/Random nudges via Claude
    """

    def __init__(self, capability: str = None, model: str = None, provider: str = None):
        self.router_config = get_router_config()
        self.capability = capability
        self.explicit_model = model
        self.explicit_provider = provider

        # Lazy import to avoid circular deps
        from ..routing.router import get_router
        self._router = get_router()

    def __call__(self, transcript: str, history: list[dict]) -> dict[str, Any]:
        """Generate a plan using the multi-model router."""
        import asyncio

        stamp = local_now().strftime("%A %d %B %Y, %H:%M")
        system_msg = SYSTEM + f" Current date and time: {stamp}. Resolve today, tomorrow and this week from it."

        # Build conversation history
        messages = [{"role": "system", "content": system_msg}]
        for h in history[-6:]:
            messages.append({"role": "user", "content": h["transcript"]})
            messages.append({"role": "assistant", "content": json.dumps({"reply": h["reply"], "steps": h["steps"]})})
        messages.append({"role": "user", "content": transcript})

        # Convert to prompt for router
        prompt = "\n".join(f"{m['role']}: {m['content']}" for m in messages)

        # Determine capability
        if self.capability:
            from ..routing.capabilities import Capability
            try:
                capability = Capability(self.capability)
            except ValueError:
                from ..routing.classifier import get_primary_capability
                capability = get_primary_capability(transcript)
        else:
            from ..routing.classifier import get_primary_capability
            capability = get_primary_capability(transcript)

        # Run async invocation
        async def _invoke():
            response = await self._router.invoke(
                prompt,
                capability=capability,
                stream=False,
            )
            return response.text

        # Run in event loop
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        try:
            text = loop.run_until_complete(_invoke())
        except Exception as e:
            # Fallback to mock on error (router is multi-provider, fallback is acceptable)
            print(f"RouterLLM error, falling back to mock: {e}")
            mock = MockModel()
            return mock(transcript, history)

        # Extract JSON from response
        try:
            return _extract_json(text)
        except ValueError:
            # One repair attempt
            repair_prompt = text + "\n\nThat was not valid JSON. Return only the JSON object with keys: reply, clarify, steps."
            async def _repair():
                resp = await self._router.invoke(repair_prompt, capability=capability, stream=False)
                return resp.text
            try:
                text = loop.run_until_complete(_repair())
                return _extract_json(text)
            except Exception:
                return {"reply": "", "clarify": "Failed to generate valid plan", "steps": []}

    async def stream(self, transcript: str, history: list[dict]) -> AsyncGenerator[str, None]:
        """Stream response from the router."""
        stamp = local_now().strftime("%A %d %B %Y, %H:%M")
        system_msg = SYSTEM + f" Current date and time: {stamp}. Resolve today, tomorrow and this week from it."

        messages = [{"role": "system", "content": system_msg}]
        for h in history[-6:]:
            messages.append({"role": "user", "content": h["transcript"]})
            messages.append({"role": "assistant", "content": json.dumps({"reply": h["reply"], "steps": h["steps"]})})
        messages.append({"role": "user", "content": transcript})

        prompt = "\n".join(f"{m['role']}: {m['content']}" for m in messages)

        if self.capability:
            from ..routing.capabilities import Capability
            try:
                capability = Capability(self.capability)
            except ValueError:
                from ..routing.classifier import get_primary_capability
                capability = get_primary_capability(transcript)
        else:
            from ..routing.classifier import get_primary_capability
            capability = get_primary_capability(transcript)

        async for chunk in self._router.invoke(prompt, capability=capability, stream=True):
            yield chunk.text


def make_router_model(capability: str = None, model: str = None, provider: str = None):
    """Factory to create a RouterLLM instance."""
    config = get_router_config()
    if config.enabled:
        return RouterLLM(capability=capability, model=model, provider=provider), f"router: {capability or 'auto'}"
    # Fallback to original behavior
    return make_model()