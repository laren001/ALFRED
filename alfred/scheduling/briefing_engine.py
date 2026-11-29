"""Briefing engine: generates proactive briefings on schedule and randomly."""

from __future__ import annotations

import asyncio
import random
from dataclasses import dataclass, field
from datetime import datetime, time as dt_time, timedelta
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Set

try:
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    HAS_ZONEINFO = True
except ImportError:
    HAS_ZONEINFO = False
    ZoneInfo = None
    ZoneInfoNotFoundError = Exception

from alfred.config.router_config import RouterConfig, get_router_config
from alfred.routing.capabilities import Capability
from alfred.routing.router import ModelRouter, get_router


class SimpleTimezone:
    """Simple fixed-offset timezone for when zoneinfo/tzdata is not available."""

    def __init__(self, offset_hours: int, name: str = None):
        self._offset = timedelta(hours=offset_hours)
        self._name = name or f"UTC{offset_hours:+d}"

    def utcoffset(self, dt):
        return self._offset

    def tzname(self, dt):
        return self._name

    def dst(self, dt):
        return timedelta(0)

    def __repr__(self):
        return f"SimpleTimezone({self._name})"


# Fallback timezones
NIGERIA_TZ = SimpleTimezone(1, "Africa/Lagos")
UTC_TZ = SimpleTimezone(0, "UTC")
FINLAND_TZ = SimpleTimezone(2, "Europe/Helsinki")


def _get_timezone(tz_name: str):
    """Get a timezone object, falling back to SimpleTimezone if zoneinfo unavailable."""
    if HAS_ZONEINFO:
        try:
            return ZoneInfo(tz_name)
        except ZoneInfoNotFoundError:
            pass
    fallbacks = {
        "Africa/Lagos": NIGERIA_TZ,
        "UTC": UTC_TZ,
        "Europe/Helsinki": FINLAND_TZ,
    }
    return fallbacks.get(tz_name, NIGERIA_TZ)


class BriefingType(Enum):
    """Types of briefings the engine can generate."""
    MORNING = "morning"
    MIDDAY = "midday"
    EVENING = "evening"
    DAILY_DIGEST = "daily_digest"
    RANDOM_NUDGE = "random_nudge"
    CONTEXTUAL = "contextual"


@dataclass
class BriefingSchedule:
    """Schedule configuration for a briefing type."""
    briefing_type: BriefingType
    time: dt_time
    enabled: bool = True
    prompt_template: str = ""
    model: str = ""
    provider: str = ""


@dataclass
class BriefingContext:
    """Context data for generating a briefing."""
    briefing_type: BriefingType
    timestamp: datetime
    user_data: Dict[str, Any] = field(default_factory=dict)
    calendar_events: List[Dict[str, Any]] = field(default_factory=list)
    recent_emails: List[Dict[str, Any]] = field(default_factory=list)
    tasks: List[Dict[str, Any]] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)


@dataclass
class BriefingResult:
    """Result of a briefing generation."""
    briefing_type: BriefingType
    content: str
    timestamp: datetime
    metadata: Dict[str, Any] = field(default_factory=dict)


class BriefingEngine:
    """
    Generates proactive briefings on schedule and randomly.

    Features:
    - Scheduled briefings (morning 7AM, midday 12PM, evening 6PM)
    - Daily digest (end of day)
    - Random nudges (15% chance per hour, 8AM-10PM)
    - Contextual briefings (triggered by events)
    """

    def __init__(
        self,
        config: Optional[RouterConfig] = None,
        router: Optional[ModelRouter] = None,
        timezone: str = "Africa/Lagos",
    ):
        self._config = config
        self._router = router
        self.timezone = _get_timezone(timezone)

        # Default schedule configuration (config values used as defaults)
        self.schedules: Dict[BriefingType, BriefingSchedule] = {
            BriefingType.MORNING: BriefingSchedule(
                briefing_type=BriefingType.MORNING,
                time=dt_time(7, 0),
                enabled=True,
                prompt_template=self._get_morning_template(),
                model="claude-sonnet-4-20250514",
                provider="anthropic",
            ),
            BriefingType.MIDDAY: BriefingSchedule(
                briefing_type=BriefingType.MIDDAY,
                time=dt_time(12, 0),
                enabled=True,
                prompt_template=self._get_midday_template(),
                model="claude-sonnet-4-20250514",
                provider="anthropic",
            ),
            BriefingType.EVENING: BriefingSchedule(
                briefing_type=BriefingType.EVENING,
                time=dt_time(18, 0),
                enabled=True,
                prompt_template=self._get_evening_template(),
                model="claude-sonnet-4-20250514",
                provider="anthropic",
            ),
            BriefingType.DAILY_DIGEST: BriefingSchedule(
                briefing_type=BriefingType.DAILY_DIGEST,
                time=dt_time(22, 0),
                enabled=True,
                prompt_template=self._get_daily_digest_template(),
                model="claude-sonnet-4-20250514",
                provider="anthropic",
            ),
        }

        # Default random nudge config
        self.nudge_probability = 0.15
        self.nudge_hours = (8, 22)
        self.nudge_templates = self._get_nudge_templates()

        # State
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._callbacks: List[Callable[[BriefingResult], Any]] = []
        self._last_nudge_check: Dict[datetime, bool] = {}
        self._generated_today: Set[BriefingType] = set()

        # Context providers (can be overridden)
        self.context_providers: Dict[str, Callable[[], Any]] = {}

    @property
    def config(self) -> RouterConfig:
        """Lazy load config."""
        if self._config is None:
            self._config = get_router_config()
            # Update schedules with config values
            for sched in self.schedules.values():
                sched.model = self._config.briefing_model
                sched.provider = self._config.briefing_provider
            self.nudge_probability = self._config.random_nudge_probability
            self.nudge_hours = self._config.random_nudge_hours
        return self._config

    @property
    def router(self) -> ModelRouter:
        """Lazy load router."""
        if self._router is None:
            self._router = get_router()
        return self._router

    def _get_morning_template(self) -> str:
        return """Generate a concise morning briefing for {date}. Include:
1. Top 3 priorities for today
2. Calendar overview (meetings, deadlines)
3. Important emails needing attention
4. Key metrics/numbers to watch
5. One motivational note

Context:
- Calendar: {calendar}
- Recent emails: {emails}
- Tasks: {tasks}
- Notes: {notes}
- Metrics: {metrics}

Keep it under 300 words. Tone: professional but warm. Use bullet points."""

    def _get_midday_template(self) -> str:
        return """Generate a midday check-in briefing for {date}. Include:
1. Progress on morning priorities
2. Upcoming afternoon calendar
3. Any urgent items that came up
4. Quick win suggestion for afternoon
5. Energy/wellbeing check

Context:
- Morning priorities: {morning_priorities}
- Calendar: {calendar}
- Recent emails: {emails}
- Completed tasks: {completed_tasks}

Keep it under 200 words. Tone: encouraging, actionable."""

    def _get_evening_template(self) -> str:
        return """Generate an evening wind-down briefing for {date}. Include:
1. What was accomplished today (wins)
2. What slipped and why
3. Top 3 priorities for tomorrow
4. Any follow-ups needed
5. One reflection prompt

Context:
- Completed tasks: {completed_tasks}
- Incomplete tasks: {incomplete_tasks}
- Calendar tomorrow: {calendar_tomorrow}
- Notes: {notes}

Keep it under 250 words. Tone: reflective, forward-looking."""

    def _get_daily_digest_template(self) -> str:
        return """Generate a comprehensive daily digest for {date}. Include:
1. Executive summary (3-4 lines)
2. Key accomplishments
3. Meetings & decisions
4. Communications summary (emails sent/received, key threads)
5. Metrics & numbers
6. Blockers & open issues
7. Tomorrow's preview

Context:
- All tasks: {tasks}
- Calendar: {calendar}
- Emails: {emails}
- Metrics: {metrics}
- Notes: {notes}

Keep it under 500 words. Tone: professional, comprehensive."""

    def _get_nudge_templates(self) -> List[str]:
        return [
            "Quick check-in: What's the one thing you need to finish before lunch?",
            "Nudge: Any blockers I can help unblock right now?",
            "Random prompt: What would make the next hour feel productive?",
            "Context check: Any emails or messages that need a quick reply?",
            "Micro-break reminder: Stand up, stretch, drink water. What's next?",
            "Priority check: Is your current task aligned with today's top 3?",
            "Quick capture: Any ideas or tasks floating in your head? Dump them here.",
        ]

    def add_callback(self, callback: Callable[[BriefingResult], Any]) -> None:
        """Add a callback to be invoked when a briefing is generated."""
        self._callbacks.append(callback)

    def set_context_provider(self, name: str, provider: Callable[[], Any]) -> None:
        """Set a context provider function."""
        self.context_providers[name] = provider

    async def generate_briefing(
        self,
        briefing_type: BriefingType,
        context: Optional[BriefingContext] = None,
    ) -> BriefingResult:
        """Generate a briefing of the specified type."""
        schedule = self.schedules.get(briefing_type)
        if not schedule:
            raise ValueError(f"No schedule for briefing type: {briefing_type}")

        # Build context if not provided
        if context is None:
            context = await self._build_context(briefing_type)

        # Format prompt
        prompt = schedule.prompt_template.format(
            date=context.timestamp.strftime("%Y-%m-%d"),
            calendar=context.calendar_events,
            emails=context.recent_emails,
            tasks=context.tasks,
            notes=context.notes,
            metrics=context.metrics,
            morning_priorities=context.user_data.get("morning_priorities", []),
            completed_tasks=context.user_data.get("completed_tasks", []),
            incomplete_tasks=context.user_data.get("incomplete_tasks", []),
            calendar_tomorrow=context.user_data.get("calendar_tomorrow", []),
        )

        # Generate using router with explicit capability
        capability_map = {
            BriefingType.MORNING: Capability.SCHEDULED_BRIEFING,
            BriefingType.MIDDAY: Capability.SCHEDULED_BRIEFING,
            BriefingType.EVENING: Capability.SCHEDULED_BRIEFING,
            BriefingType.DAILY_DIGEST: Capability.DAILY_DIGEST,
            BriefingType.RANDOM_NUDGE: Capability.RANDOM_BRIEFING,
            BriefingType.CONTEXTUAL: Capability.CONTEXTUAL_NUDGE,
        }

        capability = capability_map.get(briefing_type, Capability.CONVERSATION)

        response = await self.router.invoke(
            prompt,
            capability=capability,
            stream=False,
        )

        result = BriefingResult(
            briefing_type=briefing_type,
            content=response.text,
            timestamp=context.timestamp,
            metadata={
                "provider": response.provider,
                "model": response.model_id,
                "cost_usd": response.cost_usd,
                "latency_ms": response.latency_ms,
            },
        )

        # Invoke callbacks
        for callback in self._callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(result)
                else:
                    callback(result)
            except Exception as e:
                print(f"Briefing callback error: {e}")

        return result

    async def _build_context(self, briefing_type: BriefingType) -> BriefingContext:
        """Build context from registered providers."""
        now = datetime.now(self.timezone)
        today = now.date()

        context = BriefingContext(
            briefing_type=briefing_type,
            timestamp=now,
        )

        # Call context providers
        for name, provider in self.context_providers.items():
            try:
                data = provider()
                if asyncio.iscoroutinefunction(provider):
                    data = await data
                if name == "calendar":
                    context.calendar_events = data
                elif name == "emails":
                    context.recent_emails = data
                elif name == "tasks":
                    context.tasks = data
                elif name == "notes":
                    context.notes = data
                elif name == "metrics":
                    context.metrics = data
                else:
                    context.user_data[name] = data
            except Exception as e:
                print(f"Context provider '{name}' error: {e}")

        return context

    async def generate_random_nudge(self) -> Optional[BriefingResult]:
        """Generate a random nudge if probability hits."""
        now = datetime.now(self.timezone)
        hour = now.hour

        # Check if within nudge hours
        if not (self.nudge_hours[0] <= hour < self.nudge_hours[1]):
            return None

        # Check if already checked this hour
        hour_key = now.replace(minute=0, second=0, microsecond=0)
        if hour_key in self._last_nudge_check:
            return None

        # Roll probability
        if random.random() > self.nudge_probability:
            self._last_nudge_check[hour_key] = True
            return None

        self._last_nudge_check[hour_key] = True

        # Pick random template
        template = random.choice(self.nudge_templates)
        prompt = f"{template}\n\nCurrent time: {now.strftime('%H:%M')}. Keep response under 50 words, friendly and actionable."

        response = await self.router.invoke(
            prompt,
            capability=Capability.RANDOM_BRIEFING,
            stream=False,
        )

        result = BriefingResult(
            briefing_type=BriefingType.RANDOM_NUDGE,
            content=response.text,
            timestamp=now,
            metadata={
                "provider": response.provider,
                "model": response.model_id,
                "template": template,
            },
        )

        for callback in self._callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(result)
                else:
                    callback(result)
            except Exception as e:
                print(f"Nudge callback error: {e}")

        return result

    async def trigger_contextual_briefing(
        self,
        trigger: str,
        context_data: Dict[str, Any],
    ) -> BriefingResult:
        """Trigger a contextual briefing based on an event."""
        now = datetime.now(self.timezone)

        prompt = f"""Contextual briefing triggered by: {trigger}

Context data: {context_data}

Provide a brief, actionable response (under 100 words)."""

        response = await self.router.invoke(
            prompt,
            capability=Capability.CONTEXTUAL_NUDGE,
            stream=False,
        )

        result = BriefingResult(
            briefing_type=BriefingType.CONTEXTUAL,
            content=response.text,
            timestamp=now,
            metadata={"trigger": trigger, "context": context_data},
        )

        for callback in self._callbacks:
            try:
                if asyncio.iscoroutinefunction(callback):
                    await callback(result)
                else:
                    callback(result)
            except Exception as e:
                print(f"Contextual briefing callback error: {e}")

        return result

    async def run_scheduler(self) -> None:
        """Run the briefing scheduler loop."""
        self._running = True
        print(f"Briefing engine started (timezone: {self.timezone})")

        while self._running:
            try:
                now = datetime.now(self.timezone)
                current_time = now.time()

                # Check scheduled briefings
                for briefing_type, schedule in self.schedules.items():
                    if not schedule.enabled:
                        continue

                    # Check if it's time (within 1 minute window)
                    schedule_dt = datetime.combine(now.date(), schedule.time)
                    schedule_dt = schedule_dt.replace(tzinfo=self.timezone)

                    time_diff = abs((now - schedule_dt).total_seconds())
                    if time_diff <= 60 and briefing_type not in self._generated_today:
                        print(f"Generating scheduled {briefing_type.value} briefing...")
                        await self.generate_briefing(briefing_type)
                        self._generated_today.add(briefing_type)

                # Check random nudges
                await self.generate_random_nudge()

                # Reset daily tracking at midnight
                if now.hour == 0 and now.minute < 5:
                    self._generated_today.clear()
                    self._last_nudge_check.clear()

                # Sleep for 30 seconds
                await asyncio.sleep(30)

            except Exception as e:
                print(f"Scheduler error: {e}")
                await asyncio.sleep(60)

    def start(self) -> asyncio.Task:
        """Start the scheduler in background."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.run_scheduler())
        return self._task

    def stop(self) -> None:
        """Stop the scheduler."""
        self._running = False
        if self._task and not self._task.done():
            self._task.cancel()

    async def run_once(self, briefing_type: BriefingType) -> BriefingResult:
        """Run a single briefing on demand (for testing/manual trigger)."""
        return await self.generate_briefing(briefing_type)


# Global engine instance
_engine: Optional[BriefingEngine] = None


def get_briefing_engine() -> BriefingEngine:
    """Get the global briefing engine instance."""
    global _engine
    if _engine is None:
        _engine = BriefingEngine()
    return _engine


def reset_briefing_engine() -> None:
    """Reset the global engine (for testing)."""
    global _engine
    _engine = None