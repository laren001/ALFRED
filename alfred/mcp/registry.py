"""MCP (Model Context Protocol) Registry for Alfred.

This module provides:
1. MCP client for connecting to MCP servers
2. Tool bridge to expose MCP tools as ActionExecutor tools
3. Registry of known MCP server configurations
"""

from __future__ import annotations

import json
import os
import subprocess
import asyncio
from typing import Any, Optional, Callable
from dataclasses import dataclass, field
from pathlib import Path
from enum import Enum


class MCPTransport(str, Enum):
    """MCP transport types."""
    STDIO = "stdio"
    SSE = "sse"
    HTTP = "http"


@dataclass
class MCPServerConfig:
    """Configuration for an MCP server."""
    name: str
    transport: MCPTransport = MCPTransport.STDIO
    command: Optional[str] = None           # For stdio: command to run
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    url: Optional[str] = None               # For SSE/HTTP
    headers: dict[str, str] = field(default_factory=dict)
    enabled: bool = True
    description: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "transport": self.transport.value,
            "command": self.command,
            "args": self.args,
            "env": self.env,
            "url": self.url,
            "headers": self.headers,
            "enabled": self.enabled,
            "description": self.description,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "MCPServerConfig":
        return cls(
            name=data["name"],
            transport=MCPTransport(data.get("transport", "stdio")),
            command=data.get("command"),
            args=data.get("args", []),
            env=data.get("env", {}),
            url=data.get("url"),
            headers=data.get("headers", {}),
            enabled=data.get("enabled", True),
            description=data.get("description", ""),
        )


@dataclass
class MCPTool:
    """Represents a tool exposed by an MCP server."""
    name: str
    description: str
    input_schema: dict
    server_name: str

    def to_action_tool(self) -> dict:
        """Convert to ActionExecutor tool format."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.input_schema,
        }


class MCPClient:
    """Client for communicating with an MCP server via stdio."""

    def __init__(self, config: MCPServerConfig):
        self.config = config
        self._process: Optional[subprocess.Popen] = None
        self._tools: list[MCPTool] = []
        self._initialized = False

    def start(self) -> bool:
        """Start the MCP server process (stdio transport)."""
        if self.config.transport != MCPTransport.STDIO:
            return False

        if not self.config.command:
            return False

        env = os.environ.copy()
        env.update(self.config.env)

        try:
            self._process = subprocess.Popen(
                [self.config.command] + self.config.args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                text=True,
                bufsize=1,
            )
            return True
        except Exception as e:
            print(f"[MCP] Failed to start {self.config.name}: {e}")
            return False

    def stop(self) -> None:
        """Stop the MCP server process."""
        if self._process:
            self._process.terminate()
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
            self._process = None

    def _send_request(self, method: str, params: dict = None) -> Optional[dict]:
        """Send a JSON-RPC request and get response."""
        if not self._process or self._process.poll() is not None:
            return None

        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params or {},
        }

        try:
            self._process.stdin.write(json.dumps(request) + "\n")
            self._process.stdin.flush()

            # Read response
            line = self._process.stdout.readline()
            if not line:
                return None

            response = json.loads(line.strip())
            if "error" in response:
                print(f"[MCP] Error from {self.config.name}: {response['error']}")
                return None
            return response.get("result")
        except Exception as e:
            print(f"[MCP] Request failed: {e}")
            return None

    def initialize(self) -> bool:
        """Initialize the MCP connection and discover tools."""
        if not self.start():
            return False

        # Initialize
        result = self._send_request("initialize", {
            "protocolVersion": "2024-11-05",
            "capabilities": {},
            "clientInfo": {"name": "alfred", "version": "0.1.0"},
        })
        if not result:
            self.stop()
            return False

        # List tools
        result = self._send_request("tools/list")
        if not result:
            self.stop()
            return False

        self._tools = [
            MCPTool(
                name=t["name"],
                description=t.get("description", ""),
                input_schema=t.get("inputSchema", {}),
                server_name=self.config.name,
            )
            for t in result.get("tools", [])
        ]
        self._initialized = True
        return True

    def call_tool(self, name: str, arguments: dict) -> Optional[dict]:
        """Call a tool on the MCP server."""
        if not self._initialized:
            return None

        result = self._send_request("tools/call", {
            "name": name,
            "arguments": arguments,
        })
        return result

    @property
    def tools(self) -> list[MCPTool]:
        return self._tools

    @property
    def is_ready(self) -> bool:
        return self._initialized and self._process and self._process.poll() is None


# Known MCP server configurations
KNOWN_SERVERS: dict[str, MCPServerConfig] = {
    "filesystem": MCPServerConfig(
        name="filesystem",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "@modelcontextprotocol/server-filesystem", "."],
        description="Local filesystem access (read/write/list/search)",
    ),
    "github": MCPServerConfig(
        name="github",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "@modelcontextprotocol/server-github"],
        env={"GITHUB_PERSONAL_ACCESS_TOKEN": ""},  # Set via env
        description="GitHub API (repos, issues, PRs, files)",
    ),
    "firecrawl": MCPServerConfig(
        name="firecrawl",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "firecrawl-mcp"],
        env={"FIRECRAWL_API_KEY": ""},  # Set via env
        description="Web scraping and crawling via Firecrawl",
    ),
    "browser": MCPServerConfig(
        name="browser",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "@modelcontextprotocol/server-browser"],
        description="Browser automation (Playwright)",
    ),
    "gmail": MCPServerConfig(
        name="gmail",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "@modelcontextprotocol/server-gmail"],
        env={"GMAIL_CLIENT_ID": "", "GMAIL_CLIENT_SECRET": "", "GMAIL_REFRESH_TOKEN": ""},
        description="Gmail API (read/send/search emails)",
    ),
    "google-calendar": MCPServerConfig(
        name="google-calendar",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "@modelcontextprotocol/server-google-calendar"],
        env={"GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "GOOGLE_REFRESH_TOKEN": ""},
        description="Google Calendar API",
    ),
    "google-drive": MCPServerConfig(
        name="google-drive",
        transport=MCPTransport.STDIO,
        command="npx",
        args=["-y", "@modelcontextprotocol/server-google-drive"],
        env={"GOOGLE_CLIENT_ID": "", "GOOGLE_CLIENT_SECRET": "", "GOOGLE_REFRESH_TOKEN": ""},
        description="Google Drive API",
    ),
}


class MCPRegistry:
    """Registry of MCP servers and their tools."""

    def __init__(self, config_path: Optional[str] = None):
        self.clients: dict[str, MCPClient] = {}
        self.config_path = config_path or "alfred/mcp/servers.json"
        self._load_config()

    def _load_config(self) -> None:
        """Load server configurations from file."""
        path = Path(self.config_path)
        if path.exists():
            try:
                with open(path) as f:
                    data = json.load(f)
                for name, config_data in data.items():
                    KNOWN_SERVERS[name] = MCPServerConfig.from_dict(config_data)
            except Exception as e:
                print(f"[MCP] Failed to load config: {e}")

    def save_config(self) -> None:
        """Save current server configurations to file."""
        path = Path(self.config_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {name: config.to_dict() for name, config in KNOWN_SERVERS.items()}
        with open(path, "w") as f:
            json.dump(data, f, indent=2)

    def get_server_config(self, name: str) -> Optional[MCPServerConfig]:
        return KNOWN_SERVERS.get(name)

    def add_server(self, config: MCPServerConfig) -> None:
        KNOWN_SERVERS[config.name] = config
        self.save_config()

    def remove_server(self, name: str) -> bool:
        if name in KNOWN_SERVERS:
            del KNOWN_SERVERS[name]
            self.save_config()
            return True
        return False

    def list_servers(self) -> list[MCPServerConfig]:
        return list(KNOWN_SERVERS.values())

    def start_server(self, name: str) -> bool:
        """Start and initialize an MCP server."""
        config = self.get_server_config(name)
        if not config or not config.enabled:
            return False

        if name in self.clients:
            self.stop_server(name)

        client = MCPClient(config)
        if client.initialize():
            self.clients[name] = client
            return True
        return False

    def stop_server(self, name: str) -> None:
        """Stop an MCP server."""
        if name in self.clients:
            self.clients[name].stop()
            del self.clients[name]

    def stop_all(self) -> None:
        """Stop all MCP servers."""
        for name in list(self.clients.keys()):
            self.stop_server(name)

    def get_tool(self, server_name: str, tool_name: str) -> Optional[MCPTool]:
        """Get a specific tool from a server."""
        if server_name in self.clients:
            for tool in self.clients[server_name].tools:
                if tool.name == tool_name:
                    return tool
        return None

    def list_all_tools(self) -> list[MCPTool]:
        """List all tools from all connected servers."""
        tools = []
        for client in self.clients.values():
            tools.extend(client.tools)
        return tools

    def call_tool(self, server_name: str, tool_name: str, arguments: dict) -> Optional[dict]:
        """Call a tool on an MCP server."""
        if server_name not in self.clients:
            return None
        return self.clients[server_name].call_tool(tool_name, arguments)

    def get_connected_servers(self) -> list[str]:
        return list(self.clients.keys())


# Global instance
_registry_instance: Optional[MCPRegistry] = None


def get_registry(config_path: Optional[str] = None) -> MCPRegistry:
    """Get or create the global MCP registry."""
    global _registry_instance
    if _registry_instance is None:
        _registry_instance = MCPRegistry(config_path)
    return _registry_instance


def reset_registry() -> None:
    """Reset the global MCP registry."""
    global _registry_instance
    if _registry_instance:
        _registry_instance.stop_all()
    _registry_instance = None