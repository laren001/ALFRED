"""Intent Parser for Alfred.

Converts natural language (from STT) into structured action specifications
using an LLM classifier. Output is a deterministic JSON action spec that
the Action Executor can run.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, asdict
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Optional

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False
    anthropic = None


class ConfirmationPolicy(str, Enum):
    """When to require user confirmation before executing."""
    ALWAYS = "always"           # Always confirm
    DESTRUCTIVE = "destructive" # Confirm on write/delete/send actions
    NEVER = "never"             # No confirmation (use with caution)


class ActionCategory(str, Enum):
    """Categories of actions Alfred can perform."""
    FILESYSTEM = "filesystem"       # Read/write/list files
    APP_CONTROL = "app_control"     # Launch/close/switch apps
    WEB = "web"                     # Browse, search, scrape
    COMMUNICATION = "communication" # Email, messages, calendar
    SYSTEM = "system"               # Shell commands, settings
    QUERY = "query"                 # Information retrieval
    MEDIA = "media"                 # Play/pause/volume
    CODE = "code"                   # Git, run tests, build
    UNKNOWN = "unknown"


@dataclass
class ActionSpec:
    """Structured action specification from intent parsing.

    This is the contract between Intent Parser and Action Executor.
    All fields are designed to be deterministic and executable.
    """
    tool: str                           # Tool/function name to invoke
    args: dict[str, Any]                # Arguments for the tool
    category: ActionCategory = ActionCategory.UNKNOWN
    confirmation: ConfirmationPolicy = ConfirmationPolicy.DESTRUCTIVE
    confidence: float = 0.0             # 0.0-1.0 parser confidence
    reasoning: str = ""                 # Why this action was chosen
    original_text: str = ""             # Original user input
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    requires_confirmation: bool = True  # Computed from policy + category
    dry_run: bool = False               # If true, simulate only

    def __post_init__(self):
        # Auto-compute requires_confirmation based on policy
        if self.confirmation == ConfirmationPolicy.ALWAYS:
            self.requires_confirmation = True
        elif self.confirmation == ConfirmationPolicy.NEVER:
            self.requires_confirmation = False
        else:  # DESTRUCTIVE
            destructive_categories = {
                ActionCategory.FILESYSTEM,     # write/delete
                ActionCategory.COMMUNICATION,  # send email/message
                ActionCategory.SYSTEM,         # shell commands
                ActionCategory.CODE,           # git push, deploy
            }
            destructive_tools = {"write", "delete", "send", "execute", "push", "deploy"}
            self.requires_confirmation = (
                self.category in destructive_categories or
                any(t in self.tool.lower() for t in destructive_tools)
            )

    def to_json(self) -> str:
        """Serialize to JSON for logging/debugging."""
        data = asdict(self)
        data["category"] = self.category.value
        data["confirmation"] = self.confirmation.value
        return json.dumps(data, indent=2)

    @classmethod
    def from_json(cls, json_str: str) -> "ActionSpec":
        """Deserialize from JSON."""
        data = json.loads(json_str)
        data["category"] = ActionCategory(data["category"])
        data["confirmation"] = ConfirmationPolicy(data["confirmation"])
        return cls(**data)


# System prompt for the LLM classifier
SYSTEM_PROMPT = """You are Alfred's intent classifier. Convert natural language into a structured action specification.

AVAILABLE TOOLS (by category):

FILESYSTEM:
- read_file: {"path": "string"} — Read file contents
- write_file: {"path": "string", "content": "string"} — Write file (confirm)
- list_files: {"path": "string", "pattern": "string?"} — List directory
- delete_file: {"path": "string"} — Delete file (confirm)
- search_files: {"query": "string", "path": "string?"} — Search content

APP_CONTROL:
- launch_app: {"name": "string", "args": "string[]?"} — Launch application
- close_app: {"name": "string"} — Close application
- switch_app: {"name": "string"} — Switch to application

WEB:
- browse: {"url": "string", "action": "navigate|click|type|scroll|screenshot"} — Browser automation
- search_web: {"query": "string", "max_results": "int?"} — Web search
- fetch_url: {"url": "string"} — Fetch page content

COMMUNICATION:
- send_email: {"to": "string", "subject": "string", "body": "string", "attachments": "string[]?"} — Send email (confirm)
- read_email: {"query": "string", "max_results": "int?"} — Read emails
- calendar_event: {"title": "string", "start": "iso_datetime", "end": "iso_datetime", "description": "string?"} — Create calendar event

SYSTEM:
- execute_shell: {"command": "string", "cwd": "string?"} — Run shell command (confirm)
- get_system_info: {} — Get system status

QUERY:
- query_knowledge: {"question": "string"} — Query local knowledge base
- query_web: {"question": "string"} — Query web for facts

MEDIA:
- play_media: {"path": "string"} — Play audio/video
- control_volume: {"action": "up|down|mute|set", "level": "int?"} — Volume control

CODE:
- git_command: {"command": "string", "repo_path": "string?"} — Git operations (confirm for push)
- run_tests: {"path": "string", "pattern": "string?"} — Run tests
- build_project: {"path": "string", "target": "string?"} — Build project

RULES:
1. Choose the MOST SPECIFIC tool that matches the intent
2. If intent is ambiguous, set confidence < 0.7 and pick best guess
3. For multi-step requests, pick the FIRST action only
4. Extract ALL required args from the user's text
5. Use reasonable defaults for optional args
6. Set confirmation=DESTRUCTIVE for write/delete/send/execute actions
7. Set reasoning to explain your choice (1-2 sentences)

OUTPUT FORMAT (JSON only):
{
  "tool": "tool_name",
  "args": {"arg1": "value1", "arg2": "value2"},
  "category": "filesystem|app_control|web|communication|system|query|media|code|unknown",
  "confirmation": "always|destructive|never",
  "confidence": 0.95,
  "reasoning": "User asked to open the Unfazed drop folder, which maps to list_files on that path"
}"""


class IntentParser:
    """LLM-based intent parser converting speech to action specs."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: str = "claude-3-5-haiku-20241022",
        temperature: float = 0.0,
        max_tokens: int = 500,
    ) -> None:
        self.api_key = api_key or os.getenv("ANTHROPIC_API_KEY")
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self._client: Optional[anthropic.Anthropic] = None
        self._ready = False
        self._init_error: Optional[str] = None

    def initialize(self) -> bool:
        """Initialize the Anthropic client."""
        if not ANTHROPIC_AVAILABLE:
            self._init_error = "anthropic package not installed. Run: pip install anthropic"
            return False

        if not self.api_key:
            self._init_error = "ANTHROPIC_API_KEY not set. Required for intent parsing."
            return False

        try:
            self._client = anthropic.Anthropic(api_key=self.api_key)
            self._ready = True
            self._init_error = None
            return True
        except Exception as e:
            self._init_error = f"Failed to initialize Anthropic client: {e}"
            return False

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def error(self) -> Optional[str]:
        return self._init_error

    def parse(self, text: str, context: Optional[dict] = None) -> Optional[ActionSpec]:
        """Parse natural language text into an ActionSpec.

        Args:
            text: Transcribed user speech
            context: Optional context (current app, open files, recent actions)

        Returns:
            ActionSpec or None on failure
        """
        if not self._ready or self._client is None:
            return None

        # Build user message with context
        user_msg = f"User said: \"{text}\""
        if context:
            user_msg += f"\n\nContext: {json.dumps(context)}"

        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                temperature=self.temperature,
                system=SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_msg}],
            )

            # Extract JSON from response
            content = response.content[0].text if response.content else ""
            json_match = re.search(r"\{.*\}", content, re.DOTALL)
            if not json_match:
                print(f"[Intent] No JSON found in response: {content[:200]}")
                return None

            data = json.loads(json_match.group())

            # Create ActionSpec with original text
            spec = ActionSpec(
                tool=data["tool"],
                args=data["args"],
                category=ActionCategory(data["category"]),
                confirmation=ConfirmationPolicy(data["confirmation"]),
                confidence=data.get("confidence", 0.5),
                reasoning=data.get("reasoning", ""),
                original_text=text,
            )
            return spec

        except json.JSONDecodeError as e:
            print(f"[Intent] JSON parse error: {e}")
            return None
        except Exception as e:
            print(f"[Intent] Parse failed: {e}")
            return None

    def parse_with_fallback(self, text: str, context: Optional[dict] = None) -> ActionSpec:
        """Parse with rule-based fallback if LLM fails."""
        spec = self.parse(text, context)
        if spec is not None:
            return spec

        # Fallback: simple keyword matching
        return self._fallback_parse(text)

    def _fallback_parse(self, text: str) -> ActionSpec:
        """Simple rule-based fallback parser."""
        text_lower = text.lower()

        # File operations - list files/folder
        if any(kw in text_lower for kw in ["open", "show", "list", "read"]):
            if "folder" in text_lower or "directory" in text_lower or "files" in text_lower:
                path = "."
                if "unfazed" in text_lower:
                    path = "~/Unfazed"
                return ActionSpec(
                    tool="list_files",
                    args={"path": path},
                    category=ActionCategory.FILESYSTEM,
                    confidence=0.6,
                    reasoning="Fallback: detected 'open/show/list folder/files' pattern",
                    original_text=text,
                )
            # Check for specific file read
            if "file" in text_lower and "read" in text_lower:
                return ActionSpec(
                    tool="read_file",
                    args={"path": "."},  # Would need path extraction
                    category=ActionCategory.FILESYSTEM,
                    confidence=0.5,
                    reasoning="Fallback: detected 'read file' pattern",
                    original_text=text,
                )

        # Search files
        if any(kw in text_lower for kw in ["search", "find"]) and "file" in text_lower:
            return ActionSpec(
                tool="search_files",
                args={"query": text, "path": "."},
                category=ActionCategory.FILESYSTEM,
                confidence=0.5,
                reasoning="Fallback: detected 'search/find file' pattern",
                original_text=text,
            )

        # Web search
        if any(kw in text_lower for kw in ["search", "google", "look up"]):
            return ActionSpec(
                tool="search_web",
                args={"query": text, "max_results": 5},
                category=ActionCategory.WEB,
                confidence=0.5,
                reasoning="Fallback: detected search query",
                original_text=text,
            )

        # App launch - open/launch/start [app name]
        if any(kw in text_lower for kw in ["launch", "start"]):
            # launch/start strongly implies app
            return ActionSpec(
                tool="launch_app",
                args={"name": text},
                category=ActionCategory.APP_CONTROL,
                confidence=0.6,
                reasoning="Fallback: detected 'launch/start' pattern",
                original_text=text,
            )
        if "open" in text_lower and any(app in text_lower for app in ["notepad", "calculator", "browser", "chrome", "firefox", "edge", "vscode", "code", "terminal", "cmd", "powershell"]):
            return ActionSpec(
                tool="launch_app",
                args={"name": text},
                category=ActionCategory.APP_CONTROL,
                confidence=0.6,
                reasoning="Fallback: detected 'open [known app]' pattern",
                original_text=text,
            )

        # System info
        if any(kw in text_lower for kw in ["system info", "system status", "memory", "cpu", "disk"]):
            return ActionSpec(
                tool="get_system_info",
                args={},
                category=ActionCategory.SYSTEM,
                confidence=0.7,
                reasoning="Fallback: detected system info query",
                original_text=text,
            )

        # Shell command
        if any(kw in text_lower for kw in ["run command", "execute", "shell", "run "]):
            return ActionSpec(
                tool="execute_shell",
                args={"command": text},
                category=ActionCategory.SYSTEM,
                confidence=0.5,
                reasoning="Fallback: detected shell command",
                original_text=text,
            )

        # Default: query knowledge
        return ActionSpec(
            tool="query_knowledge",
            args={"question": text},
            category=ActionCategory.QUERY,
            confidence=0.3,
            reasoning="Fallback: no specific pattern matched, treating as query",
            original_text=text,
        )


# Global instance
_parser_instance: Optional[IntentParser] = None


def get_parser() -> IntentParser:
    """Get or create the global intent parser instance."""
    global _parser_instance
    if _parser_instance is None:
        _parser_instance = IntentParser()
        _parser_instance.initialize()
    return _parser_instance


def reset_parser() -> None:
    """Reset the global intent parser instance."""
    global _parser_instance
    _parser_instance = None