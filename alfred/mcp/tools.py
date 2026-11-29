"""MCP Tool Bridge for Alfred Action Executor.

This module bridges MCP server tools to the ActionExecutor's tool interface,
allowing MCP tools to be called like native tools.
"""

from __future__ import annotations

import json
import os
from typing import Any, Optional, Callable
from dataclasses import dataclass

from alfred.mcp.registry import MCPRegistry, MCPServerConfig, MCPTransport, get_registry
from alfred.executor.tools import ToolResult


@dataclass
class MCPToolWrapper:
    """Wraps an MCP tool as an ActionExecutor-compatible tool."""
    server_name: str
    tool_name: str
    description: str
    input_schema: dict

    def __call__(self, args: dict, dry_run: bool = False) -> ToolResult:
        """Execute the MCP tool."""
        registry = get_registry()

        if dry_run:
            return ToolResult(
                success=True,
                output=f"[DRY RUN] Would call MCP tool {self.server_name}.{self.tool_name} with args: {args}",
                dry_run=True,
            )

        if not registry.get_connected_servers():
            return ToolResult(
                success=False,
                error="No MCP servers connected. Call registry.start_server() first.",
            )

        if self.server_name not in registry.get_connected_servers():
            return ToolResult(
                success=False,
                error=f"MCP server '{self.server_name}' not connected",
            )

        try:
            result = registry.call_tool(self.server_name, self.tool_name, args)
            if result is None:
                return ToolResult(
                    success=False,
                    error=f"MCP tool call returned no result",
                )

            # MCP returns {content: [{type: "text", text: "..."}], isError: bool}
            if result.get("isError"):
                error_text = ""
                for item in result.get("content", []):
                    if item.get("type") == "text":
                        error_text += item.get("text", "")
                return ToolResult(success=False, error=error_text or "MCP tool error")

            # Extract text content
            output_text = ""
            for item in result.get("content", []):
                if item.get("type") == "text":
                    output_text += item.get("text", "")

            return ToolResult(success=True, output=output_text)

        except Exception as e:
            return ToolResult(success=False, error=f"MCP tool call failed: {e}")


def create_mcp_tools(registry: Optional[MCPRegistry] = None) -> dict[str, Callable]:
    """
    Create ActionExecutor tool wrappers for all connected MCP tools.

    Returns a dict mapping "server__tool" to callable tool functions.
    """
    registry = registry or get_registry()
    tools = {}

    for server_name in registry.get_connected_servers():
        client = registry.clients.get(server_name)
        if not client:
            continue

        for mcp_tool in client.tools:
            # Create namespaced tool name
            tool_key = f"{server_name}__{mcp_tool.name}"
            wrapper = MCPToolWrapper(
                server_name=server_name,
                tool_name=mcp_tool.name,
                description=mcp_tool.description,
                input_schema=mcp_tool.input_schema,
            )
            tools[tool_key] = wrapper

    return tools


def register_mcp_tools(executor, registry: Optional[MCPRegistry] = None) -> int:
    """
    Register all connected MCP tools with an ActionExecutor.

    Adds tools to the executor's tool registry with namespaced names.
    Returns count of tools registered.
    """
    from alfred.executor.tools import TOOL_REGISTRY

    mcp_tools = create_mcp_tools(registry)
    for name, func in mcp_tools.items():
        TOOL_REGISTRY[name] = func
    return len(mcp_tools)


# Convenience functions for common MCP servers

def ensure_filesystem_mcp(root_path: str = ".") -> bool:
    """Ensure filesystem MCP server is configured and started."""
    registry = get_registry()
    config = registry.get_server_config("filesystem")
    if not config:
        config = MCPServerConfig(
            name="filesystem",
            transport=MCPTransport.STDIO,
            command="npx",
            args=["-y", "@modelcontextprotocol/server-filesystem", root_path],
            description="Local filesystem access",
        )
        registry.add_server(config)
    return registry.start_server("filesystem")


def ensure_github_mcp(token: Optional[str] = None) -> bool:
    """Ensure GitHub MCP server is configured and started."""
    registry = get_registry()
    config = registry.get_server_config("github")
    if not config:
        config = MCPServerConfig(
            name="github",
            transport=MCPTransport.STDIO,
            command="npx",
            args=["-y", "@modelcontextprotocol/server-github"],
            env={"GITHUB_PERSONAL_ACCESS_TOKEN": token or os.getenv("GITHUB_TOKEN", "")},
            description="GitHub API",
        )
        registry.add_server(config)
    elif token:
        config.env["GITHUB_PERSONAL_ACCESS_TOKEN"] = token
    return registry.start_server("github")


def ensure_firecrawl_mcp(api_key: Optional[str] = None) -> bool:
    """Ensure Firecrawl MCP server is configured and started."""
    registry = get_registry()
    config = registry.get_server_config("firecrawl")
    if not config:
        config = MCPServerConfig(
            name="firecrawl",
            transport=MCPTransport.STDIO,
            command="npx",
            args=["-y", "firecrawl-mcp"],
            env={"FIRECRAWL_API_KEY": api_key or os.getenv("FIRECRAWL_API_KEY", "")},
            description="Web scraping via Firecrawl",
        )
        registry.add_server(config)
    elif api_key:
        config.env["FIRECRAWL_API_KEY"] = api_key
    return registry.start_server("firecrawl")


def ensure_browser_mcp() -> bool:
    """Ensure browser MCP server is configured and started."""
    registry = get_registry()
    config = registry.get_server_config("browser")
    if not config:
        config = MCPServerConfig(
            name="browser",
            transport=MCPTransport.STDIO,
            command="npx",
            args=["-y", "@modelcontextprotocol/server-browser"],
            description="Browser automation (Playwright)",
        )
        registry.add_server(config)
    return registry.start_server("browser")