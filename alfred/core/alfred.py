"""Safe, dependency-light Alfred MVP core.

This scaffold plans actions only. Integrations are deliberately dry-run until
real credentials, policies, and approval providers are added.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional
from threading import RLock
from uuid import uuid4

from .brain import MockModel, make_model, validate, make_router_model
from ..store.store import Store
from ..config.router_config import get_router_config


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RuntimeState(str, Enum):
    READY = "ready"
    MUTED = "muted"
    PAUSED = "paused"
    STOPPED = "stopped"


@dataclass
class AuditEvent:
    event: str
    actor: str
    details: dict[str, Any]
    timestamp: str = field(default_factory=now)


@dataclass
class CommandPlan:
    id: str
    actor: str
    transcript: str
    interpretation: str
    actions: list[dict[str, Any]]
    risk: str
    requires_approval: bool
    created_at: str = field(default_factory=now)
    status: str = "planned"
    reply: str = ""
    clarify: str | None = None
    source: str = ""
    results: list = field(default_factory=list)


class Alfred:
    """In-memory orchestrator for the first Alfred interaction loop."""

    def __init__(
        self,
        model=None,
        label: str = "",
        store: Store | None = None,
        enable_briefings: bool = False,
    ) -> None:
        self.store = store or Store()
        self._lock = RLock()

        # Check if router is enabled and use appropriate model
        router_config = get_router_config()
        if router_config.enabled and model is None:
            self.model, self.label = make_router_model()
        else:
            self.model, self.label = (model, label) if model else make_model()

        self.history: list[dict[str, Any]] = []
        self.state = RuntimeState.READY
        self.plans: dict[str, CommandPlan] = {}
        self.audit: list[AuditEvent] = []

        # Briefing engine (optional)
        self._briefing_engine = None
        self._briefing_task = None
        if enable_briefings and router_config.briefing_enabled:
            self._init_briefing_engine()

        self._record("runtime_ready", "system", {"state": self.state.value})

    def _init_briefing_engine(self) -> None:
        """Initialize the briefing engine with context providers."""
        try:
            from ..scheduling.briefing_engine import get_briefing_engine, BriefingContext
            from ..routing.capabilities import Capability

            self._briefing_engine = get_briefing_engine()

            # Register context providers from store
            def get_calendar():
                return self.store.data.get("calendar", [])

            def get_tasks():
                return self.store.data.get("tasks", [])

            def get_emails():
                # Would need email connector - placeholder
                return []

            def get_notes():
                return self.store.data.get("notes", [])

            def get_metrics():
                return self.store.data.get("metrics", {})

            self._briefing_engine.set_context_provider("calendar", get_calendar)
            self._briefing_engine.set_context_provider("tasks", get_tasks)
            self._briefing_engine.set_context_provider("emails", get_emails)
            self._briefing_engine.set_context_provider("notes", get_notes)
            self._briefing_engine.set_context_provider("metrics", get_metrics)

            # Add callback to store briefings
            def on_briefing(result):
                self.store.data.setdefault("briefings", []).append({
                    "type": result.briefing_type.value,
                    "content": result.content,
                    "timestamp": result.timestamp.isoformat(),
                    "metadata": result.metadata,
                })
                # Keep only last 50 briefings
                self.store.data["briefings"] = self.store.data["briefings"][-50:]
                self.store.save()

            self._briefing_engine.add_callback(on_briefing)

        except Exception as e:
            print(f"Failed to initialize briefing engine: {e}")
            self._briefing_engine = None

    def start_briefings(self) -> bool:
        """Start the briefing scheduler."""
        if self._briefing_engine and not self._briefing_task:
            import asyncio
            self._briefing_task = self._briefing_engine.start()
            return True
        return False

    def stop_briefings(self) -> None:
        """Stop the briefing scheduler."""
        if self._briefing_engine:
            self._briefing_engine.stop()
            self._briefing_task = None

    def generate_briefing(self, briefing_type: str) -> Optional[str]:
        """Generate a briefing on demand."""
        if not self._briefing_engine:
            return "Briefing engine not enabled. Set ALFRED_BRIEFING_ENABLED=true and ALFRED_ROUTER_ENABLED=true."

        try:
            from ..scheduling.briefing_engine import BriefingType
            bt = BriefingType(briefing_type)
        except ValueError:
            return f"Unknown briefing type: {briefing_type}"

        import asyncio
        try:
            loop = asyncio.get_event_loop()
        except RuntimeError:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

        result = loop.run_until_complete(self._briefing_engine.run_once(bt))
        return result.content

    def _record(self, event: str, actor: str, details: dict[str, Any]) -> None:
        self.audit.append(AuditEvent(event, actor, details))

    def _run(self, plan: CommandPlan) -> None:
        for s in plan.actions:
            if s["kind"] == "local":
                try:
                    out = self.store.run(s["tool"], s["operation"], s["params"])
                    plan.results.append({"op": f"{s['tool']}.{s['operation']}", "ok": True, "output": out})
                except (ValueError, KeyError, TypeError) as exc:
                    plan.results.append({"op": f"{s['tool']}.{s['operation']}", "ok": False, "output": f"Failed: {exc}"})
            elif s["kind"] == "external":
                plan.results.append({"op": f"{s['tool']}.{s['operation']}", "ok": True, "output": "Dry run: nothing was sent or posted (no connector yet)."})
            else:
                plan.results.append({"op": f"{s['tool']}.{s['operation']}", "ok": True, "output": "Draft is in the reply."})

    def command(self, transcript: str, actor: str = "demo-user") -> CommandPlan:
        transcript = transcript.strip()
        if not transcript:
            raise ValueError("transcript must not be empty")
        if self.state in {RuntimeState.MUTED, RuntimeState.PAUSED, RuntimeState.STOPPED}:
            raise PermissionError(f"Alfred is {self.state.value}; command rejected")
        with self._lock:
            source = self.label
            try:
                raw = self.model(transcript, self.history)
            except Exception as exc:  # network/parse failure: degrade, don't crash
                raw, source = MockModel()(transcript, self.history), f"mock (model error: {type(exc).__name__})"
            v = validate(raw, transcript)
            reply = v["reply"] or (v["clarify"] or "")
            if v["violations"]:
                reply = " ".join(v["violations"]) + " Change it in alfred/packs.py if you have decided differently."
            elif v["rejected"]:
                reply = "I can't do part of that: " + ", ".join(v["rejected"]) + " is not an allowed action."
            pending = v["needs_approval"] and bool(v["steps"])
            plan = CommandPlan(
                id=f"plan_{uuid4().hex[:10]}", actor=actor, transcript=transcript, interpretation=reply,
                actions=v["steps"], risk=v["risk"], requires_approval=pending, reply=reply, clarify=v["clarify"], source=source,
                status="blocked" if v["violations"] else "pending_approval" if pending else "needs_clarification" if v["clarify"] else "ready",
            )
            if plan.status == "ready" and plan.actions:
                self._run(plan)
                plan.status = "done"
            self.plans[plan.id] = plan
            self.history.append({"transcript": transcript, "reply": plan.reply, "steps": [{k: s[k] for k in ("tool", "operation", "params")} for s in plan.actions]})
            self.history = self.history[-10:]
            self._record("command_planned", actor, {"plan_id": plan.id, "risk": plan.risk, "status": plan.status, "transcript": transcript, "source": source})
            return plan

    def approve(self, plan_id: str, actor: str, method: str, confirmation: bool) -> CommandPlan:
        plan = self.plans[plan_id]
        if plan.status != "pending_approval":
            raise ValueError(f"plan is {plan.status}; only pending plans can be approved or cancelled")
        if self.state == RuntimeState.STOPPED:
            raise PermissionError("Alfred is stopped; approvals are disabled")
        if method not in {"checkbox", "passkey", "biometric"}:
            raise ValueError("approval method must be checkbox, passkey, or biometric")
        with self._lock:
            if not confirmation:
                plan.status = "cancelled"
                self._record("plan_cancelled", actor, {"plan_id": plan_id, "method": method})
                return plan
            self._run(plan)
            plan.status = "approved"
            self._record("plan_approved", actor, {"plan_id": plan_id, "method": method, "results": plan.results})
            return plan

    def control(self, action: str, actor: str = "demo-user") -> RuntimeState:
        transitions = {
            "mute": RuntimeState.MUTED,
            "pause": RuntimeState.PAUSED,
            "stop": RuntimeState.STOPPED,
            "resume": RuntimeState.READY,
            "start": RuntimeState.READY,
        }
        if action not in transitions:
            raise ValueError("control must be mute, pause, resume, stop, or start")
        self.state = transitions[action]
        self._record(f"runtime_{action}", actor, {"state": self.state.value})
        return self.state

    def snapshot(self) -> dict[str, Any]:
        snapshot = {
            "state": self.state.value,
            "brain": self.label,
            "orders": self.store.data["orders"],
            "calendar": self.store.data["calendar"],
            "stock": self.store.data["stock"],
            "plans": [plan.__dict__ for plan in reversed(list(self.plans.values()))],
            "audit": [event.__dict__ for event in reversed(self.audit)],
        }
        if self._briefing_engine:
            snapshot["briefings"] = self.store.data.get("briefings", [])[-10:]
            snapshot["briefing_engine_running"] = self._briefing_task is not None and not self._briefing_task.done()
        return snapshot
