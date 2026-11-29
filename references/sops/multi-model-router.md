# Multi-Model Router Implementation Plan

## Overview
Transform ALFRED from a single-model scaffold into a capability-aware model router that selects the best provider for each task.

---

## Phase 1: Foundation (Week 1)

### 1.1 Capability Registry
**File:** `alfred/routing/capabilities.py`
```python
from enum import Enum
from dataclasses import dataclass
from typing import Dict, List

class Capability(Enum):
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

@dataclass
class ModelSpec:
    provider: str
    model_id: str
    capabilities: List[Capability]
    max_tokens: int
    cost_per_1k_input: float
    cost_per_1k_output: float
    latency_tier: str  # "fast", "medium", "slow"
    supports_streaming: bool

# Registry: capability → list of models sorted by preference
CAPABILITY_REGISTRY: Dict[Capability, List[ModelSpec]] = {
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
```

### 1.2 Provider Connectors
**Files:** `alfred/connectors/`
```
alfred/connectors/
├── __init__.py
├── base.py              # Abstract base class
├── anthropic.py         # Anthropic API
├── openai.py            # OpenAI API (ChatGPT, DALL-E, GPT-Image)
├── google.py            # Google AI (Gemini, Veo)
├── perplexity.py        # Perplexity API
└── meta.py              # Meta AI (if API available)
```

**Base connector interface:**
```python
from abc import ABC, abstractmethod
from typing import AsyncIterator, Optional
from dataclasses import dataclass

@dataclass
class ModelResponse:
    content: str
    usage: dict
    model: str
    provider: str

@dataclass
class StreamChunk:
    delta: str
    done: bool

class BaseConnector(ABC):
    def __init__(self, api_key: str, model: str, **kwargs):
        self.api_key = api_key
        self.model = model

    @abstractmethod
    async def chat(self, messages: list[dict], **params) -> ModelResponse: ...

    @abstractmethod
    async def stream_chat(self, messages: list[dict], **params) -> AsyncIterator[StreamChunk]: ...

    @abstractmethod
    def count_tokens(self, text: str) -> int: ...
```

### 1.3 Model Router
**File:** `alfred/routing/router.py`
```python
from typing import Optional
from alfred.routing.capabilities import Capability, CAPABILITY_REGISTRY, ModelSpec
from alfred.connectors import get_connector

class ModelRouter:
    def __init__(self, config: "RouterConfig"):
        self.config = config
        self._connectors = {}

    def select_model(self, capability: Capability, constraints: dict = None) -> ModelSpec:
        """Select best model for capability given constraints (cost, latency, etc.)"""
        candidates = CAPABILITY_REGISTRY.get(capability, [])
        if not candidates:
            raise ValueError(f"No models registered for {capability}")

        # Filter by available credentials
        available = [m for m in candidates if self.config.has_credentials(m.provider)]
        if not available:
            raise ValueError(f"No credentials for {capability} models")

        # Apply constraints
        if constraints:
            if constraints.get("max_latency") == "fast":
                available = [m for m in available if m.latency_tier == "fast"]
            if constraints.get("max_cost_per_1k"):
                available = [m for m in available if m.cost_per_1k_input <= constraints["max_cost_per_1k"]]

        # Return highest-priority available model
        return available[0]

    def get_connector(self, spec: ModelSpec):
        key = f"{spec.provider}:{spec.model_id}"
        if key not in self._connectors:
            self._connectors[key] = get_connector(spec.provider, spec.model_id, self.config.get_key(spec.provider))
        return self._connectors[key]

    async def route(self, capability: Capability, messages: list[dict], **params) -> ModelResponse:
        spec = self.select_model(capability, params.get("constraints"))
        connector = self.get_connector(spec)
        return await connector.chat(messages, **params)
```

### 1.4 Configuration
**File:** `alfred/config/router_config.py`
```python
from dataclasses import dataclass, field
from typing import Dict, Optional
import os

@dataclass
class RouterConfig:
    anthropic_key: Optional[str] = None
    openai_key: Optional[str] = None
    google_key: Optional[str] = None
    perplexity_key: Optional[str] = None
    meta_key: Optional[str] = None

    # Model overrides
    model_overrides: Dict[str, str] = field(default_factory=dict)

    def __post_init__(self):
        self.anthropic_key = self.anthropic_key or os.getenv("ANTHROPIC_API_KEY")
        self.openai_key = self.openai_key or os.getenv("OPENAI_API_KEY")
        self.google_key = self.google_key or os.getenv("GOOGLE_API_KEY")
        self.perplexity_key = self.perplexity_key or os.getenv("PERPLEXITY_API_KEY")
        self.meta_key = self.meta_key or os.getenv("META_API_KEY")

    def has_credentials(self, provider: str) -> bool:
        return getattr(self, f"{provider}_key", None) is not None

    def get_key(self, provider: str) -> str:
        key = getattr(self, f"{provider}_key")
        if not key:
            raise ValueError(f"No API key for {provider}")
        return key
```

---

## Phase 2: Integration (Week 2)

### 2.1 Extend Brain to Use Router
**Modify:** `alfred/core/brain.py`

```python
# Add to imports
from alfred.routing.router import ModelRouter, Capability
from alfred.config.router_config import RouterConfig

# Replace make_model() with make_router()
def make_router():
    config = RouterConfig()
    return ModelRouter(config)

# In LLM class or new RouterLLM class:
class RouterLLM:
    def __init__(self, router: ModelRouter):
        self.router = router

    def __call__(self, transcript: str, history: list[dict]) -> dict[str, Any]:
        # Classify intent → capability
        capability = classify_intent(transcript)

        # Build messages with system prompt
        messages = build_messages(transcript, history)

        # Route to appropriate model
        response = await self.router.route(capability, messages)

        # Parse JSON from response
        return _extract_json(response.content)
```

### 2.2 Intent Classification
**File:** `alfred/routing/classifier.py`
```python
import re
from alfred.routing.capabilities import Capability

INTENT_PATTERNS = {
    Capability.CODING: [
        r"\b(code|implement|build|write|script|function|class|api)\b",
        r"\b(debug|fix|error|bug|traceback)\b",
    ],
    Capability.PLANNING: [
        r"\b(plan|schedule|strategy|roadmap|outline)\b",
        r"\b(brief|morning|daily)\b",
    ],
    Capability.IMAGE_GENERATION: [
        r"\b(generate|create|make)\b.*\b(image|picture|visual|logo|banner)\b",
        r"\b(draw|design)\b",
    ],
    Capability.VIDEO_GENERATION: [
        r"\b(generate|create|make)\b.*\b(video|animation|clip)\b",
    ],
    Capability.WEB_RESEARCH: [
        r"\b(research|search|find|lookup|investigate)\b",
        r"\b(trend|competitor|market)\b",
    ],
    Capability.CONVERSATION: [
        r"^(hi|hello|hey|good morning|good evening)",
        r"\b(chat|talk|discuss)\b",
    ],

    # Email intents
    Capability.EMAIL_READ: [
        r"\b(check|read|fetch|show)\b.*\b(email|mail|inbox|message)\b",
        r"\b(unread|new mail)\b",
    ],
    Capability.EMAIL_WRITE: [
        r"\b(send|write|compose|draft|reply)\b.*\b(email|mail)\b",
        r"\b(email|mail)\b.*\b(to|send)\b",
    ],
    Capability.EMAIL_PROCESS: [
        r"\b(process|organize|summarize|triage)\b.*\b(email|mail|inbox)\b",
        r"\b(inbox zero|clean up)\b",
    ],
    Capability.EMAIL_TRIAGE: [
        r"\b(triage|prioritize|filter|sort)\b.*\b(email|mail)\b",
        r"\b(urgent|important)\b.*\b(email|mail)\b",
    ],

    # Briefing intents
    Capability.SCHEDULED_BRIEFING: [
        r"\b(brief|briefing|update|summary)\b",
        r"\b(morning|midday|evening)\s+(brief|update)\b",
    ],
    Capability.DAILY_DIGEST: [
        r"\b(digest|daily\s+(summary|wrap|review))\b",
        r"\b(end\s+of\s+day|eod)\b",
    ],
    Capability.RANDOM_BRIEFING: [
        r"\b(nudge|insight|remind|thought)\b",
        r"\b(surprise\s+me|random)\b",
    ],
}

def classify_intent(transcript: str) -> Capability:
    text = transcript.lower()
    scores = {}
    for cap, patterns in INTENT_PATTERNS.items():
        scores[cap] = sum(1 for p in patterns if re.search(p, text))
    return max(scores, key=scores.get) if max(scores.values()) > 0 else Capability.CONVERSATION
```

---

## Phase 3: Connectors Implementation (Week 2-3)

### 3.1 Anthropic Connector
```python
# alfred/connectors/anthropic.py
import anthropic
from alfred.connectors.base import BaseConnector, ModelResponse, StreamChunk

class AnthropicConnector(BaseConnector):
    def __init__(self, api_key: str, model: str):
        super().__init__(api_key, model)
        self.client = anthropic.AsyncAnthropic(api_key=api_key)

    async def chat(self, messages: list[dict], **params) -> ModelResponse:
        # Convert OpenAI format to Anthropic
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        user_messages = [m for m in messages if m["role"] != "system"]

        resp = await self.client.messages.create(
            model=self.model,
            system=system,
            messages=user_messages,
            max_tokens=params.get("max_tokens", 4000),
            temperature=params.get("temperature", 0),
        )
        return ModelResponse(
            content=resp.content[0].text,
            usage={"input": resp.usage.input_tokens, "output": resp.usage.output_tokens},
            model=self.model,
            provider="anthropic",
        )
```

### 3.2 OpenAI Connector (ChatGPT + DALL-E + GPT-Image)
```python
# alfred/connectors/openai.py
from openai import AsyncOpenAI
from alfred.connectors.base import BaseConnector, ModelResponse

class OpenAIConnector(BaseConnector):
    def __init__(self, api_key: str, model: str):
        super().__init__(api_key, model)
        self.client = AsyncOpenAI(api_key=api_key)

    async def chat(self, messages: list[dict], **params) -> ModelResponse:
        resp = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=params.get("temperature", 0),
            max_tokens=params.get("max_tokens", 4000),
        )
        return ModelResponse(
            content=resp.choices[0].message.content,
            usage={"input": resp.usage.prompt_tokens, "output": resp.usage.completion_tokens},
            model=self.model,
            provider="openai",
        )

    async def generate_image(self, prompt: str, **params):
        # For DALL-E / GPT-Image models
        resp = await self.client.images.generate(
            model=self.model,
            prompt=prompt,
            **params
        )
        return resp.data[0].url
```

### 3.3 Google Connector (Gemini + Veo)
```python
# alfred/connectors/google.py
import google.generativeai as genai
from alfred.connectors.base import BaseConnector, ModelResponse

class GoogleConnector(BaseConnector):
    def __init__(self, api_key: str, model: str):
        super().__init__(api_key, model)
        genai.configure(api_key=api_key)
        self.model = genai.GenerativeModel(model)

    async def chat(self, messages: list[dict], **params) -> ModelResponse:
        # Convert to Gemini format
        chat = self.model.start_chat()
        for m in messages:
            if m["role"] == "user":
                chat.send_message(m["content"])
        resp = await chat.send_message_async(messages[-1]["content"])
        return ModelResponse(
            content=resp.text,
            usage={},  # Gemini doesn't return usage in same way
            model=self.model,
            provider="google",
        )

    async def generate_video(self, prompt: str, **params):
        # Veo API (when available)
        pass
```

### 3.4 Perplexity Connector
```python
# alfred/connectors/perplexity.py
from openai import AsyncOpenAI  # Perplexity uses OpenAI-compatible API
from alfred.connectors.base import BaseConnector, ModelResponse

class PerplexityConnector(BaseConnector):
    def __init__(self, api_key: str, model: str):
        super().__init__(api_key, model)
        self.client = AsyncOpenAI(api_key=api_key, base_url="https://api.perplexity.ai")

    async def chat(self, messages: list[dict], **params) -> ModelResponse:
        resp = await self.client.chat.completions.create(
            model=self.model,
            messages=messages,
            temperature=params.get("temperature", 0.2),
            max_tokens=params.get("max_tokens", 4000),
        )
        return ModelResponse(...)
```

### 3.5 Email Connector (Gmail / IMAP / SMTP)
**File:** `alfred/connectors/email.py`
```python
# alfred/connectors/email.py
import imaplib
import smtplib
import email
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import List, Optional
from dataclasses import dataclass
from alfred.connectors.base import BaseConnector, ModelResponse

@dataclass
class EmailMessage:
    id: str
    from_addr: str
    to_addr: str
    subject: str
    body: str
    date: str
    is_unread: bool

@dataclass
class EmailConfig:
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    username: str = ""
    password: str = ""  # App password

class EmailConnector:
    """Gmail/IMAP connector for reading, sending, and processing emails."""
    
    def __init__(self, config: EmailConfig):
        self.config = config
        self._imap: Optional[imaplib.IMAP4_SSL] = None
        self._smtp: Optional[smtplib.SMTP] = None

    def connect(self) -> bool:
        try:
            self._imap = imaplib.IMAP4_SSL(self.config.imap_host, self.config.imap_port)
            self._imap.login(self.config.username, self.config.password)
            self._imap.select("INBOX")
            return True
        except Exception as e:
            print(f"[Email] IMAP connection failed: {e}")
            return False

    def fetch_unread(self, limit: int = 50) -> List[EmailMessage]:
        if not self._imap:
            self.connect()
        _, messages = self._imap.search(None, "UNSEEN")
        ids = messages[0].split()[-limit:]
        emails = []
        for id_ in ids:
            _, data = self._imap.fetch(id_, "(RFC822)")
            msg = email.message_from_bytes(data[0][1])
            emails.append(EmailMessage(
                id=id_.decode(),
                from_addr=msg["From"],
                to_addr=msg["To"],
                subject=msg["Subject"],
                body=self._extract_body(msg),
                date=msg["Date"],
                is_unread=True,
            ))
        return emails

    def fetch_recent(self, days: int = 7, limit: int = 100) -> List[EmailMessage]:
        if not self._imap:
            self.connect()
        since = (datetime.now() - timedelta(days=days)).strftime("%d-%b-%Y")
        _, messages = self._imap.search(None, f"SINCE {since}")
        ids = messages[0].split()[-limit:]
        # ... similar to fetch_unread
        return []

    def send(self, to: str, subject: str, body: str, html: bool = False) -> bool:
        try:
            msg = MIMEMultipart("alternative")
            msg["From"] = self.config.username
            msg["To"] = to
            msg["Subject"] = subject
            msg.attach(MIMEText(body, "html" if html else "plain"))
            
            with smtplib.SMTP(self.config.smtp_host, self.config.smtp_port) as server:
                server.starttls()
                server.login(self.config.username, self.config.password)
                server.send_message(msg)
            return True
        except Exception as e:
            print(f"[Email] Send failed: {e}")
            return False

    def mark_read(self, email_id: str) -> bool:
        try:
            self._imap.store(email_id, "+FLAGS", "\\Seen")
            return True
        except Exception:
            return False

    def _extract_body(self, msg) -> str:
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    return part.get_payload(decode=True).decode(errors="ignore")
        return msg.get_payload(decode=True).decode(errors="ignore")

    def close(self):
        if self._imap:
            self._imap.close()
            self._imap.logout()
```

### 3.6 Scheduler & Briefing Engine
**File:** `alfred/scheduling/briefing_engine.py`
```python
# alfred/scheduling/briefing_engine.py
import asyncio
import random
from datetime import datetime, time, timedelta
from typing import Callable, Optional, List
from dataclasses import dataclass, field
from enum import Enum
from alfred.routing.capabilities import Capability
from alfred.routing.router import ModelRouter

class BriefingType(Enum):
    MORNING = "morning"           # 7:00 AM - daily plan, calendar, priorities
    MIDDAY = "midday"             # 12:00 PM - progress check, blockers
    EVENING = "evening"           # 6:00 PM - wrap-up, tomorrow prep
    RANDOM_NUDGE = "random_nudge" # Random - contextual insight
    URGENT = "urgent"             # Immediate - high-priority alert

@dataclass
class BriefingSchedule:
    morning_time: time = time(7, 0)
    midday_time: time = time(12, 0)
    evening_time: time = time(18, 0)
    nudge_probability_per_hour: float = 0.15  # 15% chance each hour
    nudge_hours: tuple = (8, 22)  # Only between 8 AM - 10 PM
    timezone_offset: int = 1  # UTC+1 (Nigeria)

@dataclass
class BriefingContext:
    user_name: str = "Boss"
    current_time: datetime = field(default_factory=datetime.now)
    today_schedule: List[dict] = field(default_factory=list)
    open_orders: int = 0
    unpaid_orders: int = 0
    stock_levels: dict = field(default_factory=dict)
    new_emails: int = 0
    urgent_emails: List[dict] = field(default_factory=list)
    weather: str = ""
    custom_context: dict = field(default_factory=dict)

class BriefingEngine:
    """Generates and delivers scheduled + random briefings via ALFRED."""
    
    def __init__(
        self,
        router: ModelRouter,
        schedule: BriefingSchedule,
        notifier: Callable[[str, BriefingType], None],  # callback to deliver (text, type)
        context_provider: Callable[[], BriefingContext],
    ):
        self.router = router
        self.schedule = schedule
        self.notifier = notifier
        self.context_provider = context_provider
        self._running = False
        self._task: Optional[asyncio.Task] = None

    async def start(self):
        self._running = True
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _run_loop(self):
        while self._running:
            now = datetime.now()
            await self._check_scheduled_briefings(now)
            await self._check_random_nudge(now)
            await asyncio.sleep(60)  # Check every minute

    async def _check_scheduled_briefings(self, now: datetime):
        current_time = now.time()
        
        # Morning briefing
        if self._time_matches(current_time, self.schedule.morning_time):
            await self._deliver_briefing(BriefingType.MORNING)
        
        # Midday briefing
        if self._time_matches(current_time, self.schedule.midday_time):
            await self._deliver_briefing(BriefingType.MIDDAY)
        
        # Evening briefing
        if self._time_matches(current_time, self.schedule.evening_time):
            await self._deliver_briefing(BriefingType.EVENING)

    async def _check_random_nudge(self, now: datetime):
        hour = now.hour
        if not (self.schedule.nudge_hours[0] <= hour <= self.schedule.nudge_hours[1]):
            return
        if random.random() < self.schedule.nudge_probability_per_hour:
            await self._deliver_briefing(BriefingType.RANDOM_NUDGE)

    def _time_matches(self, current: time, target: time) -> bool:
        return current.hour == target.hour and current.minute == target.minute

    async def _deliver_briefing(self, briefing_type: BriefingType):
        context = self.context_provider()
        prompt = self._build_prompt(briefing_type, context)
        
        capability_map = {
            BriefingType.MORNING: Capability.SCHEDULED_BRIEFING,
            BriefingType.MIDDAY: Capability.SCHEDULED_BRIEFING,
            BriefingType.EVENING: Capability.DAILY_DIGEST,
            BriefingType.RANDOM_NUDGE: Capability.RANDOM_BRIEFING,
            BriefingType.URGENT: Capability.CONTEXTUAL_NUDGE,
        }
        
        response = await self.router.route(
            capability_map[briefing_type],
            [{"role": "user", "content": prompt}],
            constraints={"max_latency": "fast" if briefing_type == BriefingType.RANDOM_NUDGE else "medium"}
        )
        
        self.notifier(response.content, briefing_type)

    def _build_prompt(self, briefing_type: BriefingType, ctx: BriefingContext) -> str:
        base = f"You are Alfred briefing {ctx.user_name} at {ctx.current_time.strftime('%H:%M')}. "
        
        prompts = {
            BriefingType.MORNING: (
                base + "Give a concise morning briefing: today's calendar, top 3 priorities, "
                f"{ctx.open_orders} open orders ({ctx.unpaid_orders} unpaid), "
                f"stock: {ctx.stock_levels}, {ctx.new_emails} new emails. "
                "Tone: professional, confident, under 100 words."
            ),
            BriefingType.MIDDAY: (
                base + "Midday check-in. Progress on morning priorities? Any blockers? "
                f"Orders: {ctx.open_orders} open. Emails: {ctx.new_emails} new. "
                "Tone: supportive, action-oriented, under 80 words."
            ),
            BriefingType.EVENING: (
                base + "Evening wrap-up. What was accomplished? What needs tomorrow? "
                f"Outstanding: {ctx.unpaid_orders} unpaid orders. "
                "Tone: reflective, forward-looking, under 100 words."
            ),
            BriefingType.RANDOM_NUDGE: (
                base + "Random contextual nudge. Share one relevant insight: "
                "a trend, a follow-up reminder, a quick win, or a strategic thought. "
                f"Context: {ctx.custom_context}. Tone: conversational, valuable, under 60 words."
            ),
        }
        return prompts.get(briefing_type, base + "Provide a brief update.")

# Integration with Alfred core
def create_briefing_engine(alfred_instance, router: ModelRouter) -> BriefingEngine:
    """Factory to create briefing engine wired to Alfred instance."""
    
    def context_provider() -> BriefingContext:
        snap = alfred_instance.snapshot()
        return BriefingContext(
            open_orders=len([o for o in snap["orders"] if o["status"] != "delivered"]),
            unpaid_orders=len([o for o in snap["orders"] if o["status"] == "awaiting_payment"]),
            stock_levels=snap["stock"],
            # Add email counts when email connector integrated
        )
    
    def notifier(text: str, btype: BriefingType):
        # Deliver via TTS, web UI, or push notification
        alfred_instance._record(f"briefing_{btype.value}", "system", {"content": text})
        # TODO: Push to frontend via WebSocket / SSE
    
    return BriefingEngine(router, BriefingSchedule(), notifier, context_provider)
```

---

## Phase 4: Environment & Config (Week 1)

### 4.1 Updated `.env.example`
```bash
# Core (existing)
HF_TOKEN=
HF_MODEL=

# Multi-model router (new)
ANTHROPIC_API_KEY=
OPENAI_API_KEY=
GOOGLE_API_KEY=
PERPLEXITY_API_KEY=
META_API_KEY=

# Email (Gmail app password)
GMAIL_USERNAME=
GMAIL_APP_PASSWORD=

# Router behavior
ALFRED_ROUTER_ENABLED=1
ALFRED_DEFAULT_CAPABILITY=conversation

# Briefing schedule
ALFRED_BRIEFING_ENABLED=1
ALFRED_MORNING_TIME=07:00
ALFRED_MIDDAY_TIME=12:00
ALFRED_EVENING_TIME=18:00
ALFRED_NUDGE_PROBABILITY=0.15
ALFRED_TIMEZONE_OFFSET=1
```

### 4.2 Updated `pyproject.toml`
```toml
[project.optional-dependencies]
router = [
    "anthropic>=0.30",
    "openai>=1.30",
    "google-generativeai>=0.7",
    "httpx>=0.27",
]
email = [
    "aiosmtplib>=2.0",
    "aioimaplib>=0.9",
]
scheduling = [
    "apscheduler>=3.10",
    "pytz>=2024.1",
]
full = [
    "anthropic>=0.30",
    "openai>=1.30",
    "google-generativeai>=0.7",
    "httpx>=0.27",
    "aiosmtplib>=2.0",
    "aioimaplib>=0.9",
    "apscheduler>=3.10",
    "pytz>=2024.1",
]
```

---

## Phase 5: Testing & Validation (Week 3)

### 5.1 Router Tests
```python
# tests/test_router.py
import pytest
from alfred.routing.router import ModelRouter
from alfred.routing.capabilities import Capability
from alfred.config.router_config import RouterConfig

def test_selects_claude_for_coding():
    config = RouterConfig(anthropic_key="test")
    router = ModelRouter(config)
    spec = router.select_model(Capability.CODING)
    assert spec.provider == "anthropic"
    assert "opus" in spec.model_id or "sonnet" in spec.model_id

def test_fallback_when_no_credentials():
    config = RouterConfig()  # No keys
    router = ModelRouter(config)
    with pytest.raises(ValueError):
        router.select_model(Capability.CODING)

def test_intent_classification():
    from alfred.routing.classifier import classify_intent
    from alfred.routing.capabilities import Capability

    assert classify_intent("write a python function to parse JSON") == Capability.CODING
    assert classify_intent("generate an image of a cat") == Capability.IMAGE_GENERATION
    assert classify_intent("research AI trends") == Capability.WEB_RESEARCH
```

### 5.2 Integration Tests
```python
# tests/test_integration.py
@pytest.mark.asyncio
async def test_full_routing_flow():
    from alfred.core.brain import make_router
    router = make_router()
    # Mock or skip if no keys
    ...
```

---

## Phase 6: Email Integration (Week 3-4)

### 6.1 Email Connector + Intent Classification
- Add `EMAIL_READ`, `EMAIL_WRITE`, `EMAIL_PROCESS`, `EMAIL_TRIAGE` to classifier
- Implement `EmailConnector` with Gmail IMAP/SMTP
- Add email tools to `alfred/packs.py`:
  - `email.read_unread` (auto)
  - `email.send` (approve)
  - `email.triage` (auto)
  - `email.summarize` (draft)

### 6.2 Email Security & Privacy
- Store only app password in `.env`, never full credentials
- Process emails locally; never send raw email content to LLMs
- Extract metadata (from, subject, date) for triage
- Body content only sent to LLM for summarization on demand

### 6.3 Email Tests
```python
# tests/test_email.py
@pytest.mark.asyncio
async def test_email_fetch():
    from alfred.connectors.email import EmailConnector, EmailConfig
    config = EmailConfig(username="test", password="app_pass")
    # Mock IMAP/SMTP
    ...

def test_email_triage_classification():
    from alfred.routing.classifier import classify_intent
    assert classify_intent("check my unread emails") == Capability.EMAIL_READ
    assert classify_intent("send email to john about the order") == Capability.EMAIL_WRITE
```

---

## Phase 7: Proactive Briefing System (Week 4)

### 7.1 Briefing Engine + Scheduler
- Add `BriefingEngine` with scheduled (morning/midday/evening) + random nudges
- Timezone-aware (Nigeria UTC+1)
- Configurable probabilities and time windows
- Integration with Alfred's snapshot for context

### 7.2 Briefing Types & Prompts
| Type | Trigger | Model | Prompt Focus |
|------|---------|-------|--------------|
| Morning | 7:00 AM | Sonnet | Calendar, priorities, orders, stock, emails |
| Midday | 12:00 PM | Sonnet | Progress, blockers, quick wins |
| Evening | 6:00 PM | Sonnet | Accomplishments, tomorrow prep |
| Random Nudge | 15%/hr (8-22h) | Haiku | Insight, reminder, trend, strategic thought |
| Urgent | Event-driven | Haiku | Immediate action needed |

### 7.3 Delivery Channels
- TTS (Kokoro) → spoken briefing
- Web UI → toast/notification
- Push notification (future)
- Email digest (future)

### 7.4 Briefing Tests
```python
# tests/test_briefing.py
@pytest.mark.asyncio
async def test_scheduled_briefing():
    from alfred.scheduling.briefing_engine import BriefingEngine, BriefingType
    # Mock router, verify briefing delivered at correct time
    ...

def test_random_nudge_probability():
    from alfred.scheduling.briefing_engine import BriefingSchedule
    schedule = BriefingSchedule(nudge_probability_per_hour=1.0)
    # Should trigger every hour in range
    ...
```

---

## Migration Path

| Step | Action | Backward Compatible |
|------|--------|---------------------|
| 1 | Add `alfred/routing/` + `alfred/connectors/` | ✅ Yes |
| 2 | Add `RouterConfig` + capability registry | ✅ Yes |
| 3 | Implement connectors (one at a time) | ✅ Yes |
| 4 | Add `RouterLLM` alongside existing `LLM` | ✅ Yes |
| 5 | Update `make_model()` → `make_router()` with feature flag | ✅ Yes |
| 6 | Add intent classifier | ✅ Yes |
| 7 | Switch default to router when `ALFRED_ROUTER_ENABLED=1` | ✅ Yes |
| 8 | Deprecate single-model path | ⚠️ Breaking |

---

## File Tree After Implementation

```
alfred/
├── config/
│   ├── env.py
│   └── router_config.py          # NEW
├── connectors/
│   ├── __init__.py               # NEW
│   ├── base.py                   # NEW
│   ├── anthropic.py              # NEW
│   ├── openai.py                 # NEW
│   ├── google.py                 # NEW
│   ├── perplexity.py             # NEW
│   ├── meta.py                   # NEW
│   └── email.py                  # NEW (Gmail/IMAP/SMTP)
├── routing/
│   ├── __init__.py               # NEW
│   ├── capabilities.py           # NEW
│   ├── router.py                 # NEW
│   └── classifier.py             # NEW
├── scheduling/
│   ├── __init__.py               # NEW
│   ├── briefing_engine.py        # NEW (scheduled + random briefings)
│   └── briefing_schedule.py      # NEW (timezone-aware schedule)
├── core/
│   ├── brain.py                  # MODIFIED: add RouterLLM
│   └── alfred.py                 # MODIFIED: use router + briefing engine
└── ...
```

---

## Estimated Effort

| Phase | Files | Lines | Time |
|-------|-------|-------|------|
| 1: Foundation | 4 | ~300 | 2 days |
| 2: Integration | 3 | ~200 | 2 days |
| 3: Core Connectors | 5 | ~400 | 3 days |
| 4: Config | 2 | ~50 | 0.5 days |
| 5: Testing (Core) | 2 | ~150 | 1.5 days |
| 6: Email Integration | 3 | ~350 | 2 days |
| 7: Proactive Briefings | 3 | ~300 | 2 days |
| **Total** | **22** | **~1750** | **~13.5 days** |

---

## Next Steps

1. **Create `references/sops/multi-model-router.md`** with this plan (done above)
2. **Run `/level-up`** to scaffold the routing module structure
3. **Implement Phase 1** (capability registry + base connector)
4. **Add Anthropic connector first** (highest priority for planning/coding)
5. **Add OpenAI connector** (image generation)
6. **Add Google connector** (video generation)
7. **Add Perplexity connector** (research)
8. **Wire into brain.py** with feature flag
9. **Write tests** and verify routing works
10. **Phase 6: Email** — Gmail connector + triage/send tools
11. **Phase 7: Briefings** — Scheduler + briefing engine + TTS delivery