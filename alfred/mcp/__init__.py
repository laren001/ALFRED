"""MCP (Model Context Protocol) Integration for Alfred.

Provides:
- MCPRegistry: Manages MCP server connections and tool discovery
- MCPClient: Communicates with MCP servers via stdio
- Tool bridge: Exposes MCP tools as ActionExecutor tools

Usage:
    from alfred.mcp import get_registry, ensure_filesystem_mcp, register_mcp_tools
    from alfred.executor import get_executor

    # Start filesystem MCP server
    ensure_filesystem_mcp("~/Projects")

    # Register MCP tools with executor
    registry = get_registry()
    executor = get_executor()
    register_mcp_tools(executor)

    # Now you can call MCP tools via executor
    result = executor.execute(ActionSpec(tool="filesystem__read_file", args={"path": "test.txt"}))
"""

from alfred.mcp.registry import (
    MCPRegistry,
    MCPClient,
    MCPServerConfig,
    MCPTransport,
    MCPTool,
    KNOWN_SERVERS,
    get_registry,
    reset_registry,
)

from alfred.mcp.tools import (
    MCPToolWrapper,
    create_mcp_tools,
    register_mcp_tools,
    ensure_filesystem_mcp,
    ensure_github_mcp,
    ensure_firecrawl_mcp,
    ensure_browser_mcp,
)

__all__ = [
    # Registry
    "MCPRegistry",
    "MCPClient",
    "MCPServerConfig",
    "MCPTransport",
    "MCPTool",
    "KNOWN_SERVERS",
    "get_registry",
    "reset_registry",
    # Tools
    "MCPToolWrapper",
    "create_mcp_tools",
    "register_mcp_tools",
    "ensure_filesystem_mcp",
    "ensure_github_mcp",
    "ensure_firecrawl_mcp",
    "ensure_browser_mcp",
]