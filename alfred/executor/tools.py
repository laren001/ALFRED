"""Tool implementations for Alfred Action Executor.

Each tool is a deterministic function that executes a specific action.
Tools are organized by category matching the Intent Parser's ActionCategory.
"""

from __future__ import annotations

import os
import json
import subprocess
import shutil
import webbrowser
from pathlib import Path
from typing import Any, Optional
from dataclasses import dataclass

# Optional imports for extended functionality
try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

try:
    import anthropic
    ANTHROPIC_AVAILABLE = True
except ImportError:
    ANTHROPIC_AVAILABLE = False


@dataclass
class ToolResult:
    """Result of a tool execution."""
    success: bool
    output: Any = None
    error: Optional[str] = None
    dry_run: bool = False

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "dry_run": self.dry_run,
        }


def _expand_path(path: str) -> Path:
    """Expand user home and environment variables in path."""
    return Path(os.path.expandvars(os.path.expanduser(path))).resolve()


# =============================================================================
# FILESYSTEM TOOLS
# =============================================================================

def read_file(args: dict, dry_run: bool = False) -> ToolResult:
    """Read file contents."""
    path = _expand_path(args.get("path", ""))

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would read: {path}", dry_run=True)

    try:
        if not path.exists():
            return ToolResult(success=False, error=f"File not found: {path}")
        if not path.is_file():
            return ToolResult(success=False, error=f"Not a file: {path}")

        content = path.read_text(encoding="utf-8")
        return ToolResult(success=True, output=content)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def write_file(args: dict, dry_run: bool = False) -> ToolResult:
    """Write file contents."""
    path = _expand_path(args.get("path", ""))
    content = args.get("content", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would write {len(content)} chars to: {path}", dry_run=True)

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return ToolResult(success=True, output=f"Written {len(content)} chars to {path}")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def list_files(args: dict, dry_run: bool = False) -> ToolResult:
    """List directory contents."""
    path = _expand_path(args.get("path", "."))
    pattern = args.get("pattern", "*")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would list: {path} (pattern: {pattern})", dry_run=True)

    try:
        if not path.exists():
            return ToolResult(success=False, error=f"Path not found: {path}")
        if not path.is_dir():
            return ToolResult(success=False, error=f"Not a directory: {path}")

        files = []
        for item in path.glob(pattern):
            files.append({
                "name": item.name,
                "path": str(item),
                "type": "dir" if item.is_dir() else "file",
                "size": item.stat().st_size if item.is_file() else None,
            })
        return ToolResult(success=True, output=files)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def delete_file(args: dict, dry_run: bool = False) -> ToolResult:
    """Delete a file."""
    path = _expand_path(args.get("path", ""))

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would delete: {path}", dry_run=True)

    try:
        if not path.exists():
            return ToolResult(success=False, error=f"File not found: {path}")
        if path.is_dir():
            shutil.rmtree(path)
            return ToolResult(success=True, output=f"Deleted directory: {path}")
        else:
            path.unlink()
            return ToolResult(success=True, output=f"Deleted file: {path}")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def search_files(args: dict, dry_run: bool = False) -> ToolResult:
    """Search file contents."""
    query = args.get("query", "")
    path = _expand_path(args.get("path", "."))

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would search for '{query}' in: {path}", dry_run=True)

    try:
        if not path.exists():
            return ToolResult(success=False, error=f"Path not found: {path}")

        results = []
        for file_path in path.rglob("*"):
            if file_path.is_file() and file_path.suffix in {".py", ".js", ".ts", ".md", ".txt", ".json", ".yaml", ".yml", ".toml", ".cfg", ".ini"}:
                try:
                    content = file_path.read_text(encoding="utf-8")
                    if query.lower() in content.lower():
                        # Find line numbers
                        lines = content.splitlines()
                        matches = [i+1 for i, line in enumerate(lines) if query.lower() in line.lower()]
                        results.append({
                            "file": str(file_path),
                            "matches": matches[:10],  # Limit to first 10 matches
                        })
                except Exception:
                    continue  # Skip binary/unreadable files

        return ToolResult(success=True, output=results)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


# =============================================================================
# APP CONTROL TOOLS
# =============================================================================

def launch_app(args: dict, dry_run: bool = False) -> ToolResult:
    """Launch an application."""
    name = args.get("name", "")
    app_args = args.get("args", [])

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would launch: {name} {' '.join(app_args)}", dry_run=True)

    try:
        # Windows-specific app launching
        if os.name == "nt":
            # Try common locations
            candidates = [
                name,
                f"{name}.exe",
                f"C:\\Program Files\\{name}\\{name}.exe",
                f"C:\\Program Files (x86)\\{name}\\{name}.exe",
                os.path.expandvars(f"%LOCALAPPDATA%\\{name}\\{name}.exe"),
            ]

            for candidate in candidates:
                try:
                    if os.path.exists(candidate):
                        subprocess.Popen([candidate] + app_args, shell=False)
                        return ToolResult(success=True, output=f"Launched: {candidate}")
                except Exception:
                    continue

            # Fallback: try start command
            subprocess.Popen(f"start {name}", shell=True)
            return ToolResult(success=True, output=f"Launched via start: {name}")
        else:
            subprocess.Popen([name] + app_args)
            return ToolResult(success=True, output=f"Launched: {name}")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def close_app(args: dict, dry_run: bool = False) -> ToolResult:
    """Close an application."""
    name = args.get("name", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would close: {name}", dry_run=True)

    try:
        if os.name == "nt":
            result = subprocess.run(["taskkill", "/IM", f"{name}.exe", "/F"], capture_output=True, text=True)
            if result.returncode == 0:
                return ToolResult(success=True, output=f"Closed: {name}")
            else:
                return ToolResult(success=False, error=f"Process not found: {name}")
        else:
            subprocess.run(["pkill", "-f", name])
            return ToolResult(success=True, output=f"Closed: {name}")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def switch_app(args: dict, dry_run: bool = False) -> ToolResult:
    """Switch to an application (Windows only - uses Alt+Tab simulation)."""
    name = args.get("name", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would switch to: {name}", dry_run=True)

    # This is a placeholder - actual implementation would need pywin32 or similar
    return ToolResult(success=False, error="switch_app not fully implemented - requires pywin32")


# =============================================================================
# WEB TOOLS
# =============================================================================

def browse(args: dict, dry_run: bool = False) -> ToolResult:
    """Browser automation (navigate, click, type, scroll, screenshot)."""
    url = args.get("url", "")
    action = args.get("action", "navigate")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would {action}: {url}", dry_run=True)

    if action == "navigate":
        try:
            webbrowser.open(url)
            return ToolResult(success=True, output=f"Opened browser: {url}")
        except Exception as e:
            return ToolResult(success=False, error=str(e))

    # Other actions (click, type, scroll, screenshot) require playwright/selenium
    return ToolResult(success=False, error=f"Browser action '{action}' requires playwright (not installed)")


def search_web(args: dict, dry_run: bool = False) -> ToolResult:
    """Web search using DuckDuckGo HTML scrape (no API key needed)."""
    query = args.get("query", "")
    max_results = args.get("max_results", 5)

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would search web for: {query}", dry_run=True)

    if not REQUESTS_AVAILABLE:
        return ToolResult(success=False, error="requests package not installed")

    try:
        # DuckDuckGo HTML scrape
        url = "https://html.duckduckgo.com/html/"
        params = {"q": query}
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

        response = requests.post(url, data=params, headers=headers, timeout=10)
        response.raise_for_status()

        # Parse results (simplified)
        from html.parser import HTMLParser

        class ResultParser(HTMLParser):
            def __init__(self):
                super().__init__()
                self.results = []
                self.in_result = False
                self.current = {}
                self.data_buffer = ""

            def handle_starttag(self, tag, attrs):
                attrs = dict(attrs)
                if tag == "a" and attrs.get("class") == "result__url":
                    self.in_result = True
                    self.current = {"url": attrs.get("href", "")}
                elif tag == "a" and attrs.get("class") == "result__snippet":
                    self.in_result = True

            def handle_data(self, data):
                if self.in_result:
                    self.data_buffer += data

            def handle_endtag(self, tag):
                if self.in_result and tag == "a":
                    if "title" not in self.current:
                        self.current["title"] = self.data_buffer.strip()
                    elif "snippet" not in self.current:
                        self.current["snippet"] = self.data_buffer.strip()
                    self.data_buffer = ""
                    if "title" in self.current and "snippet" in self.current:
                        self.results.append(self.current)
                        self.in_result = False

        parser = ResultParser()
        parser.feed(response.text)

        return ToolResult(success=True, output=parser.results[:max_results])
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def fetch_url(args: dict, dry_run: bool = False) -> ToolResult:
    """Fetch page content."""
    url = args.get("url", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would fetch: {url}", dry_run=True)

    if not REQUESTS_AVAILABLE:
        return ToolResult(success=False, error="requests package not installed")

    try:
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return ToolResult(success=True, output=response.text[:5000])  # Limit output
    except Exception as e:
        return ToolResult(success=False, error=str(e))


# =============================================================================
# COMMUNICATION TOOLS
# =============================================================================

def send_email(args: dict, dry_run: bool = False) -> ToolResult:
    """Send email (placeholder - requires SMTP config)."""
    to = args.get("to", "")
    subject = args.get("subject", "")
    body = args.get("body", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would send email to: {to}, subject: {subject}", dry_run=True)

    return ToolResult(success=False, error="send_email requires SMTP configuration (not configured)")


def read_email(args: dict, dry_run: bool = False) -> ToolResult:
    """Read emails (placeholder - requires IMAP config)."""
    query = args.get("query", "")
    max_results = args.get("max_results", 10)

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would read emails matching: {query}", dry_run=True)

    return ToolResult(success=False, error="read_email requires IMAP configuration (not configured)")


def calendar_event(args: dict, dry_run: bool = False) -> ToolResult:
    """Create calendar event (placeholder - requires Google Calendar API)."""
    title = args.get("title", "")
    start = args.get("start", "")
    end = args.get("end", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would create event: {title} ({start} - {end})", dry_run=True)

    return ToolResult(success=False, error="calendar_event requires Google Calendar API (not configured)")


# =============================================================================
# SYSTEM TOOLS
# =============================================================================

def execute_shell(args: dict, dry_run: bool = False) -> ToolResult:
    """Execute shell command."""
    command = args.get("command", "")
    cwd = args.get("cwd", ".")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would execute: {command} (cwd: {cwd})", dry_run=True)

    try:
        cwd_path = _expand_path(cwd)
        result = subprocess.run(
            command,
            shell=True,
            cwd=cwd_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return ToolResult(
            success=result.returncode == 0,
            output=result.stdout if result.returncode == 0 else result.stderr,
            error=result.stderr if result.returncode != 0 else None,
        )
    except subprocess.TimeoutExpired:
        return ToolResult(success=False, error="Command timed out (30s)")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def get_system_info(args: dict, dry_run: bool = False) -> ToolResult:
    """Get system information."""
    if dry_run:
        return ToolResult(success=True, output="[DRY RUN] Would get system info", dry_run=True)

    try:
        import platform
        import psutil

        info = {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cpu_count": psutil.cpu_count(),
            "memory_total_gb": round(psutil.virtual_memory().total / (1024**3), 1),
            "memory_available_gb": round(psutil.virtual_memory().available / (1024**3), 1),
            "disk_usage": {
                "total_gb": round(psutil.disk_usage("/").total / (1024**3), 1),
                "free_gb": round(psutil.disk_usage("/").free / (1024**3), 1),
            } if os.name != "nt" else {
                "total_gb": round(psutil.disk_usage("C:\\").total / (1024**3), 1),
                "free_gb": round(psutil.disk_usage("C:\\").free / (1024**3), 1),
            },
        }
        return ToolResult(success=True, output=info)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


# =============================================================================
# QUERY TOOLS
# =============================================================================

def query_knowledge(args: dict, dry_run: bool = False) -> ToolResult:
    """Query local knowledge base (placeholder for vector store)."""
    question = args.get("question", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would query knowledge: {question}", dry_run=True)

    # Placeholder - will integrate with local vector store later
    return ToolResult(
        success=True,
        output="Knowledge base query not yet implemented. Vector store integration pending."
    )


def query_web(args: dict, dry_run: bool = False) -> ToolResult:
    """Query web for facts using search + LLM synthesis."""
    question = args.get("question", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would query web for: {question}", dry_run=True)

    if not REQUESTS_AVAILABLE or not ANTHROPIC_AVAILABLE:
        return ToolResult(success=False, error="Requires requests and anthropic packages")

    try:
        # First search
        search_result = search_web({"query": question, "max_results": 3})
        if not search_result.success:
            return search_result

        # Synthesize with LLM
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            return ToolResult(success=False, error="ANTHROPIC_API_KEY not set")

        client = anthropic.Anthropic(api_key=api_key)
        context = "\n".join([
            f"Source {i+1}: {r.get('title', '')} - {r.get('snippet', '')}"
            for i, r in enumerate(search_result.output)
        ])

        response = client.messages.create(
            model="claude-3-5-haiku-20241022",
            max_tokens=500,
            temperature=0.0,
            messages=[{
                "role": "user",
                "content": f"Answer this question based on the search results:\n\nQuestion: {question}\n\nSearch Results:\n{context}\n\nProvide a concise answer with citations."
            }]
        )

        answer = response.content[0].text if response.content else "No answer generated"
        return ToolResult(success=True, output=answer)
    except Exception as e:
        return ToolResult(success=False, error=str(e))


# =============================================================================
# MEDIA TOOLS
# =============================================================================

def play_media(args: dict, dry_run: bool = False) -> ToolResult:
    """Play audio/video file."""
    path = _expand_path(args.get("path", ""))

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would play: {path}", dry_run=True)

    try:
        if os.name == "nt":
            os.startfile(str(path))  # Windows default player
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return ToolResult(success=True, output=f"Playing: {path}")
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def control_volume(args: dict, dry_run: bool = False) -> ToolResult:
    """Control system volume (placeholder - requires pycaw on Windows)."""
    action = args.get("action", "up")
    level = args.get("level")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would {action} volume" + (f" to {level}" if level else ""), dry_run=True)

    return ToolResult(success=False, error="control_volume requires pycaw (Windows) or pulsectl (Linux)")


# =============================================================================
# CODE TOOLS
# =============================================================================

def git_command(args: dict, dry_run: bool = False) -> ToolResult:
    """Run git command."""
    command = args.get("command", "")
    repo_path = _expand_path(args.get("repo_path", "."))

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would run: git {command} (in {repo_path})", dry_run=True)

    try:
        result = subprocess.run(
            f"git {command}",
            shell=True,
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return ToolResult(
            success=result.returncode == 0,
            output=result.stdout if result.returncode == 0 else result.stderr,
            error=result.stderr if result.returncode != 0 else None,
        )
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def run_tests(args: dict, dry_run: bool = False) -> ToolResult:
    """Run tests (pytest)."""
    path = args.get("path", ".")
    pattern = args.get("pattern", "test_*.py")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would run tests: {pattern} in {path}", dry_run=True)

    try:
        result = subprocess.run(
            ["python", "-m", "pytest", path, "-k", pattern, "-v"],
            capture_output=True,
            text=True,
            timeout=120,
        )
        return ToolResult(
            success=result.returncode == 0,
            output=result.stdout,
            error=result.stderr if result.returncode != 0 else None,
        )
    except Exception as e:
        return ToolResult(success=False, error=str(e))


def build_project(args: dict, dry_run: bool = False) -> ToolResult:
    """Build project (placeholder - detects build system)."""
    path = _expand_path(args.get("path", "."))
    target = args.get("target", "")

    if dry_run:
        return ToolResult(success=True, output=f"[DRY RUN] Would build: {path} (target: {target})", dry_run=True)

    # Detect build system
    if (path / "package.json").exists():
        cmd = "npm run build" + (f" -- {target}" if target else "")
    elif (path / "pyproject.toml").exists() or (path / "setup.py").exists():
        cmd = "python -m build" + (f" --target {target}" if target else "")
    elif (path / "Cargo.toml").exists():
        cmd = "cargo build --release" + (f" --target {target}" if target else "")
    else:
        return ToolResult(success=False, error="No recognized build system found")

    try:
        result = subprocess.run(cmd, shell=True, cwd=path, capture_output=True, text=True, timeout=180)
        return ToolResult(
            success=result.returncode == 0,
            output=result.stdout,
            error=result.stderr if result.returncode != 0 else None,
        )
    except Exception as e:
        return ToolResult(success=False, error=str(e))


# =============================================================================
# TOOL REGISTRY
# =============================================================================

TOOL_REGISTRY: dict[str, callable] = {
    # Filesystem
    "read_file": read_file,
    "write_file": write_file,
    "list_files": list_files,
    "delete_file": delete_file,
    "search_files": search_files,
    # App Control
    "launch_app": launch_app,
    "close_app": close_app,
    "switch_app": switch_app,
    # Web
    "browse": browse,
    "search_web": search_web,
    "fetch_url": fetch_url,
    # Communication
    "send_email": send_email,
    "read_email": read_email,
    "calendar_event": calendar_event,
    # System
    "execute_shell": execute_shell,
    "get_system_info": get_system_info,
    # Query
    "query_knowledge": query_knowledge,
    "query_web": query_web,
    # Media
    "play_media": play_media,
    "control_volume": control_volume,
    # Code
    "git_command": git_command,
    "run_tests": run_tests,
    "build_project": build_project,
}


def get_tool(tool_name: str) -> Optional[callable]:
    """Get tool function by name."""
    return TOOL_REGISTRY.get(tool_name)


def list_tools() -> list[str]:
    """List all available tool names."""
    return list(TOOL_REGISTRY.keys())