"""Action Executor for Alfred.

Executes ActionSpec objects from the Intent Parser with dry-run/confirm gates.
Follows the WAT model: deterministic tool execution, orchestrated by the agent.
"""

from __future__ import annotations

import os
import json
from typing import Any, Optional, Callable
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum

from alfred.intent.parser import ActionSpec, ActionCategory, ConfirmationPolicy
from alfred.executor.tools import ToolResult, get_tool, list_tools


class ExecutionMode(str, Enum):
    """Execution mode for the executor."""
    DRY_RUN = "dry_run"       # Simulate only, no side effects
    CONFIRM = "confirm"       # Require confirmation for destructive actions
    AUTO = "auto"             # Execute without confirmation (dangerous!)


@dataclass
class ExecutionResult:
    """Result of executing an ActionSpec."""
    success: bool
    action_spec: ActionSpec
    tool_result: Optional[ToolResult] = None
    error: Optional[str] = None
    confirmation_requested: bool = False
    confirmed: bool = False
    executed_at: str = field(default_factory=lambda: datetime.now().isoformat())
    execution_time_ms: float = 0.0

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "action_spec": self.action_spec.to_json() if hasattr(self.action_spec, 'to_json') else str(self.action_spec),
            "tool_result": self.tool_result.to_dict() if self.tool_result else None,
            "error": self.error,
            "confirmation_requested": self.confirmation_requested,
            "confirmed": self.confirmed,
            "executed_at": self.executed_at,
            "execution_time_ms": self.execution_time_ms,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2)


class ActionExecutor:
    """Executes ActionSpec objects with dry-run/confirm gates."""

    def __init__(
        self,
        mode: ExecutionMode = ExecutionMode.CONFIRM,
        confirm_callback: Optional[Callable[[ActionSpec], bool]] = None,
        allowed_tools: Optional[list[str]] = None,
        blocked_tools: Optional[list[str]] = None,
    ) -> None:
        """
        Initialize the Action Executor.

        Args:
            mode: Execution mode (DRY_RUN, CONFIRM, AUTO)
            confirm_callback: Function to call for confirmation prompts.
                            Should accept ActionSpec and return True/False.
                            If None, uses console input.
            allowed_tools: Whitelist of allowed tool names (None = all)
            blocked_tools: Blacklist of blocked tool names
        """
        self.mode = mode
        self.confirm_callback = confirm_callback
        self.allowed_tools = set(allowed_tools) if allowed_tools else None
        self.blocked_tools = set(blocked_tools) if blocked_tools else set()
        self.execution_history: list[ExecutionResult] = []

    def _is_tool_allowed(self, tool_name: str) -> bool:
        """Check if tool is allowed to execute."""
        if self.blocked_tools and tool_name in self.blocked_tools:
            return False
        if self.allowed_tools is not None and tool_name not in self.allowed_tools:
            return False
        return True

    def _request_confirmation(self, spec: ActionSpec) -> bool:
        """Request user confirmation for an action."""
        if self.confirm_callback:
            return self.confirm_callback(spec)

        # Default: console prompt
        print("\n" + "=" * 60)
        print("⚠️  CONFIRMATION REQUIRED")
        print("=" * 60)
        print(f"Action: {spec.tool}")
        print(f"Category: {spec.category.value}")
        print(f"Args: {json.dumps(spec.args, indent=2)}")
        print(f"Reasoning: {spec.reasoning}")
        print(f"Confidence: {spec.confidence:.0%}")
        print("-" * 60)

        if self.mode == ExecutionMode.DRY_RUN:
            print("Mode: DRY RUN (simulation only)")
            return True

        response = input("Execute this action? [y/N]: ").strip().lower()
        return response in ("y", "yes")

    def _execute_tool(self, spec: ActionSpec, dry_run: bool = False) -> ToolResult:
        """Execute the tool specified in ActionSpec."""
        tool_func = get_tool(spec.tool)

        if not tool_func:
            return ToolResult(
                success=False,
                error=f"Unknown tool: {spec.tool}. Available: {list_tools()}"
            )

        # Check if tool is allowed
        if not self._is_tool_allowed(spec.tool):
            return ToolResult(
                success=False,
                error=f"Tool '{spec.tool}' is blocked or not in allowed list"
            )

        try:
            return tool_func(spec.args, dry_run=dry_run)
        except Exception as e:
            return ToolResult(success=False, error=f"Tool execution failed: {e}")

    def execute(self, spec: ActionSpec) -> ExecutionResult:
        """
        Execute an ActionSpec with appropriate gates.

        Flow:
        1. Validate tool exists and is allowed
        2. Check if confirmation required (based on mode + spec.confirmation)
        3. If dry_run mode or spec.dry_run: simulate only
        4. If confirmation required: request confirmation
        5. Execute tool
        6. Record result in history
        """
        import time
        start_time = time.time()

        # Validate tool
        tool_func = get_tool(spec.tool)
        if not tool_func:
            result = ExecutionResult(
                success=False,
                action_spec=spec,
                error=f"Unknown tool: {spec.tool}. Available: {list_tools()}",
                execution_time_ms=(time.time() - start_time) * 1000,
            )
            self.execution_history.append(result)
            return result

        if not self._is_tool_allowed(spec.tool):
            result = ExecutionResult(
                success=False,
                action_spec=spec,
                error=f"Tool '{spec.tool}' is blocked or not in allowed list",
                execution_time_ms=(time.time() - start_time) * 1000,
            )
            self.execution_history.append(result)
            return result

        # Determine if we need confirmation
        needs_confirmation = False
        if self.mode == ExecutionMode.AUTO:
            needs_confirmation = False
        elif self.mode == ExecutionMode.DRY_RUN:
            needs_confirmation = False  # Dry run doesn't need confirmation
        elif spec.requires_confirmation:
            needs_confirmation = True

        # Dry run mode or spec.dry_run flag
        is_dry_run = self.mode == ExecutionMode.DRY_RUN or spec.dry_run

        # Request confirmation if needed
        confirmed = False
        if needs_confirmation and not is_dry_run:
            confirmed = self._request_confirmation(spec)
            if not confirmed:
                result = ExecutionResult(
                    success=False,
                    action_spec=spec,
                    error="User declined confirmation",
                    confirmation_requested=True,
                    confirmed=False,
                    execution_time_ms=(time.time() - start_time) * 1000,
                )
                self.execution_history.append(result)
                return result

        # Execute (or simulate)
        tool_result = self._execute_tool(spec, dry_run=is_dry_run)

        result = ExecutionResult(
            success=tool_result.success,
            action_spec=spec,
            tool_result=tool_result,
            error=tool_result.error,
            confirmation_requested=needs_confirmation,
            confirmed=confirmed or is_dry_run,
            execution_time_ms=(time.time() - start_time) * 1000,
        )

        self.execution_history.append(result)
        return result

    def execute_batch(self, specs: list[ActionSpec], stop_on_failure: bool = True) -> list[ExecutionResult]:
        """Execute multiple ActionSpecs in sequence."""
        results = []
        for spec in specs:
            result = self.execute(spec)
            results.append(result)
            if stop_on_failure and not result.success:
                break
        return results

    def get_history(self, limit: Optional[int] = None) -> list[ExecutionResult]:
        """Get execution history."""
        if limit:
            return self.execution_history[-limit:]
        return self.execution_history

    def clear_history(self) -> None:
        """Clear execution history."""
        self.execution_history.clear()


# Global instance
_executor_instance: Optional[ActionExecutor] = None


def get_executor(
    mode: ExecutionMode = ExecutionMode.CONFIRM,
    confirm_callback: Optional[Callable[[ActionSpec], bool]] = None,
    allowed_tools: Optional[list[str]] = None,
    blocked_tools: Optional[list[str]] = None,
) -> ActionExecutor:
    """Get or create the global action executor instance."""
    global _executor_instance
    if _executor_instance is None:
        _executor_instance = ActionExecutor(
            mode=mode,
            confirm_callback=confirm_callback,
            allowed_tools=allowed_tools,
            blocked_tools=blocked_tools,
        )
    return _executor_instance


def reset_executor() -> None:
    """Reset the global action executor instance."""
    global _executor_instance
    _executor_instance = None


# Convenience function for quick execution
def execute_action(
    text: str,
    context: Optional[dict] = None,
    mode: ExecutionMode = ExecutionMode.CONFIRM,
) -> ExecutionResult:
    """
    Convenience: parse text to ActionSpec and execute in one call.

    Uses the global IntentParser and ActionExecutor.
    """
    from alfred.intent.parser import get_parser

    parser = get_parser()
    spec = parser.parse_with_fallback(text, context)

    executor = get_executor(mode=mode)
    return executor.execute(spec)