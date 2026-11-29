"""Local Alfred demo server. Run: python -m alfred.server"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from ..core.alfred import Alfred
from ..intake.intake import Intake
from ..tts.tts import get_tts

# New multi-model routing imports
from ..routing import (
    get_router,
    classify_intent,
    get_primary_capability,
    is_email_related,
    is_briefing_related,
    Capability,
    list_all_capabilities,
    list_all_models,
)
from ..connectors import EmailConnector
from ..scheduling import get_briefing_engine, BriefingType

ROOT = Path(__file__).resolve().parent.parent.parent
FRONTEND_DIR = ROOT / "frontend"
# Enable briefings by default when server runs
app = Alfred(enable_briefings=True)
intake = Intake(app.store)
tts = get_tts()


def send_json(handler: BaseHTTPRequestHandler, status: int, payload: dict) -> None:
    body = json.dumps(payload, default=str).encode()
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/state":
                send_json(self, 200, app.snapshot())
                return

            if parsed.path == "/api/tts/voices":
                send_json(self, 200, {"voices": tts.get_available_voices(), "default": tts.default_voice})
                return

            # New routing endpoints
            if parsed.path == "/api/route/models":
                send_json(self, 200, {"models": list_all_models(), "capabilities": [c.value for c in list_all_capabilities()]})
                return

            if parsed.path == "/api/route/health":
                router = get_router()
                send_json(self, 200, router.health_check())
                return

            if parsed.path == "/api/briefing/schedule":
                engine = get_briefing_engine()
                briefings = []
                for bt in BriefingType:
                    sched = engine.schedules.get(bt)
                    if sched:
                        briefings.append({
                            "type": bt.value,
                            "time": sched.time.strftime("%H:%M"),
                            "enabled": sched.enabled,
                            "model": sched.model,
                            "provider": sched.provider,
                        })
                upcoming = []
                from ..scheduling.briefing_schedule import get_upcoming_briefings, get_nigeria_schedule
                schedule = get_nigeria_schedule()
                for b in get_upcoming_briefings(schedule, hours_ahead=24):
                    upcoming.append({
                        "type": b["type"],
                        "time": b["time"].isoformat(),
                        "in_hours": b["in_hours"],
                    })
                send_json(self, 200, {"scheduled": briefings, "upcoming": upcoming})
                return

            if parsed.path in {
                "/audio/alfred-onboarding.wav",
                "/audio/alfred-test-reply.wav",
                "/audio/alfred-welcome.wav",
                "/audio/alfred-plan-ready.wav",
                "/audio/alfred-approved.wav",
                "/audio/alfred-cancelled.wav",
                "/audio/alfred-stopped.wav",
                "/audio/alfred-ready.wav",
            }:
                audio_path = FRONTEND_DIR / parsed.path.removeprefix("/")
                if audio_path.exists():
                    content = audio_path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "audio/wav")
                    self.send_header("Content-Length", str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
                    return
                send_json(self, 404, {"error": "audio_not_found"})
                return

            if parsed.path == "/intake":
                content = (FRONTEND_DIR / "intake.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

            if parsed.path in {"/", "/index.html"}:
                content = (FRONTEND_DIR / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)
                return

            if parsed.path == "/test":
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"test ok")
                return

            # Serve static files from frontend directory (JS, CSS, etc.)
            if parsed.path.startswith("/"):
                static_path = FRONTEND_DIR / parsed.path.lstrip("/")
                if static_path.exists() and static_path.is_file() and static_path.suffix in {".js", ".css", ".map", ".json", ".png", ".jpg", ".svg", ".ico", ".woff", ".woff2"}:
                    mime_types = {
                        ".js": "application/javascript",
                        ".css": "text/css",
                        ".map": "application/json",
                        ".json": "application/json",
                        ".png": "image/png",
                        ".jpg": "image/jpeg",
                        ".jpeg": "image/jpeg",
                        ".svg": "image/svg+xml",
                        ".ico": "image/x-icon",
                        ".woff": "font/woff",
                        ".woff2": "font/woff2",
                    }
                    content = static_path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", mime_types.get(static_path.suffix, "application/octet-stream"))
                    self.send_header("Content-Length", str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
                    self.wfile.flush()
                    return

            send_json(self, 404, {"error": "not_found"})
        except Exception as e:
            print(f"[SERVER ERROR] do_GET failed: {e}", flush=True)
            import traceback
            traceback.print_exc()
            try:
                send_json(self, 500, {"error": f"server_error: {e}"})
            except:
                pass

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        try:
            payload = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            send_json(self, 400, {"error": "invalid_json"})
            return
        parsed = urlparse(self.path)
        actor = payload.get("actor", "demo-user")
        try:
            if parsed.path == "/api/commands":
                plan = app.command(payload.get("transcript", ""), actor)
                send_json(self, 200, {"plan": plan.__dict__})
            elif parsed.path.startswith("/api/plans/") and parsed.path.endswith("/approve"):
                plan_id = parsed.path.split("/")[3]
                plan = app.approve(plan_id, actor, payload.get("method", "checkbox"), bool(payload.get("confirmation")))
                send_json(self, 200, {"plan": plan.__dict__})
            elif parsed.path == "/api/intake":
                send_json(self, 200, intake.handle(str(payload.get("session", "anon"))[:64], payload.get("message", "")))
            elif parsed.path == "/api/control":
                state = app.control(payload.get("action", ""), actor)
                send_json(self, 200, {"state": state.value})
            elif parsed.path == "/api/tts":
                text = payload.get("text", "").strip()
                voice = payload.get("voice", "alfred")
                speed = float(payload.get("speed", 1.0))
                if not text:
                    send_json(self, 400, {"error": "text required"})
                    return
                audio_bytes = tts.synthesize(text, voice=voice, speed=speed)
                if audio_bytes is None:
                    send_json(self, 503, {"error": "tts_unavailable", "detail": tts.error or "not initialized"})
                    return
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.send_header("Content-Length", str(len(audio_bytes)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(audio_bytes)
            elif parsed.path == "/api/tts/voices":
                send_json(self, 200, {"voices": tts.get_available_voices(), "default": tts.default_voice})
            # New routing endpoints
            elif parsed.path == "/api/route/classify":
                text = payload.get("text", "")
                if not text:
                    send_json(self, 400, {"error": "text required"})
                    return
                results = classify_intent(text, top_k=3)
                send_json(self, 200, {
                    "text": text,
                    "classifications": [
                        {"capability": cap.value, "confidence": round(conf, 3)}
                        for cap, conf in results
                    ],
                    "primary": get_primary_capability(text).value,
                    "is_email": is_email_related(text),
                    "is_briefing": is_briefing_related(text),
                })
                return
            # Email endpoints
            elif parsed.path == "/api/email/read":
                router = get_router()
                result = router.invoke_email(
                    "read",
                    folder=payload.get("folder", "INBOX"),
                    limit=payload.get("limit", 20),
                    offset=payload.get("offset", 0),
                    unread_only=payload.get("unread_only", False),
                    since_days=payload.get("since_days", 7),
                )
                send_json(self, 200, {"result": result.__dict__})
                return
            elif parsed.path == "/api/email/write":
                # Draft email - returns draft for approval
                required = ["to", "subject", "body"]
                for field in required:
                    if not payload.get(field):
                        send_json(self, 400, {"error": f"{field} required"})
                        return
                router = get_router()
                result = router.invoke_email(
                    "write",
                    to=payload["to"],
                    subject=payload["subject"],
                    body=payload["body"],
                    cc=payload.get("cc"),
                    bcc=payload.get("bcc"),
                    html_body=payload.get("html_body"),
                    save_as_draft=True,
                )
                send_json(self, 200, {"result": result.__dict__, "status": "draft_saved"})
                return
            elif parsed.path == "/api/email/send":
                # Send email - requires approval flow
                required = ["to", "subject", "body"]
                for field in required:
                    if not payload.get(field):
                        send_json(self, 400, {"error": f"{field} required"})
                        return
                # Check if this is a confirmed send (after approval) or initial request
                if payload.get("confirm") is True:
                    router = get_router()
                    result = router.invoke_email(
                        "send",
                        to=payload["to"],
                        subject=payload["subject"],
                        body=payload["body"],
                        cc=payload.get("cc"),
                        bcc=payload.get("bcc"),
                        html_body=payload.get("html_body"),
                    )
                    send_json(self, 200, {"result": result.__dict__, "status": "sent"})
                else:
                    # Return what would be sent for approval
                    send_json(self, 200, {
                        "status": "pending_approval",
                        "preview": {
                            "to": payload["to"],
                            "subject": payload["subject"],
                            "body": payload["body"][:200] + ("..." if len(payload["body"]) > 200 else ""),
                            "cc": payload.get("cc"),
                            "bcc": payload.get("bcc"),
                        },
                        "message": "Set 'confirm': true to send, or modify and resend"
                    })
                return
            elif parsed.path == "/api/email/triage":
                uids = payload.get("uids", [])
                action = payload.get("action", "")
                if not uids or not action:
                    send_json(self, 400, {"error": "uids and action required"})
                    return
                valid_actions = {"read", "unread", "flag", "unflag", "archive", "delete", "spam"}
                if action not in valid_actions:
                    send_json(self, 400, {"error": f"action must be one of: {', '.join(valid_actions)}"})
                    return
                router = get_router()
                result = router.invoke_email("triage", uids=uids, action=action)
                send_json(self, 200, {"result": result.__dict__})
                return
            elif parsed.path == "/api/email/process":
                uids = payload.get("uids", [])
                task = payload.get("task", "")
                if not uids or not task:
                    send_json(self, 400, {"error": "uids and task required"})
                    return
                valid_tasks = {"summarize", "extract_action_items", "extract_contacts", "categorize"}
                if task not in valid_tasks:
                    send_json(self, 400, {"error": f"task must be one of: {', '.join(valid_tasks)}"})
                    return
                router = get_router()
                result = router.invoke_email("process", uids=uids, task=task)
                send_json(self, 200, {"result": result.__dict__})
                return
            # Briefing endpoints
            elif parsed.path == "/api/briefing/generate":
                briefing_type = payload.get("type", "")
                if not briefing_type:
                    send_json(self, 400, {"error": "type required (morning/midday/evening/digest/nudge/contextual)"})
                    return
                try:
                    bt = BriefingType(briefing_type)
                except ValueError:
                    send_json(self, 400, {"error": f"invalid type: {briefing_type}"})
                    return
                result = app.generate_briefing(briefing_type)
                send_json(self, 200, {"type": briefing_type, "content": result})
                return
            elif parsed.path == "/api/briefing/start":
                started = app.start_briefings()
                send_json(self, 200, {"started": started, "message": "Briefing scheduler started" if started else "Already running or not enabled"})
                return
            elif parsed.path == "/api/briefing/stop":
                app.stop_briefings()
                send_json(self, 200, {"stopped": True, "message": "Briefing scheduler stopped"})
                return
            elif parsed.path == "/api/briefing/nudge":
                # Trigger a random nudge
                import asyncio
                engine = get_briefing_engine()
                try:
                    loop = asyncio.get_event_loop()
                except RuntimeError:
                    loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(loop)
                result = loop.run_until_complete(engine.generate_random_nudge())
                if result:
                    send_json(self, 200, {"type": "nudge", "content": result.content})
                else:
                    send_json(self, 200, {"type": "nudge", "content": None, "message": "No nudge generated (outside hours or probability check failed)"})
                return
            else:
                send_json(self, 404, {"error": "not_found"})
        except KeyError:
            send_json(self, 404, {"error": "plan_not_found"})
        except (ValueError, PermissionError) as exc:
            send_json(self, 409, {"error": str(exc)})
        except Exception as exc:
            send_json(self, 500, {"error": f"server_error: {type(exc).__name__}: {exc}"})


def main() -> None:
    host = os.getenv("ALFRED_HOST", "127.0.0.1")
    port = int(os.getenv("ALFRED_PORT", "8765"))
    print(f"Alfred demo listening on http://{host}:{port}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()


if __name__ == "__main__":
    main()