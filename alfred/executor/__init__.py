"""Action Executor for Alfred.

Executes ActionSpec objects from the Intent Parser with dry-run/confirm gates.
Follows the WAT model: deterministic tool execution, orchestrated by the agent.

Usage:
    from alfred.executor import ActionExecutor, ExecutionMode, execute_action

    # Quick execution (parse + execute)
    result = execute_action("Open the Unfazed drop folder")

    # Or use the executor directly
    executor = ActionExecutor(mode=ExecutionMode.CONFIRM)
    result = executor.execute(action_spec)
"""

from alfred.executor.executor import (
    ActionExecutor,
    ExecutionMode,
    ExecutionResult,
    get_executor,
    reset_executor,
    execute_action,
)

from alfred.executor.tools import (
    ToolResult,
    get_tool,
    list_tools,
)

__all__ = [
    # Executor
    "ActionExecutor",
    "ExecutionMode",
    "ExecutionResult",
    "get_executor",
    "reset_executor",
    "execute_action",
    # Tools
    "ToolResult",
    "get_tool",
    "list_tools",
]