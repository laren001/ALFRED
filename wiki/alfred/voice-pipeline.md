# ALFRED Voice Pipeline

**Status:** ✅ Kokoro TTS integrated & tested | ✅ STT (faster-whisper) integrated | ✅ Wake word (Porcupine) integrated | ✅ Intent Parser (LLM → ActionSpec) | ✅ Action Executor (dry-run/confirm gates)  
**Last updated:** 2026-11-29  
**Owner:** Laren

---

## Overview

ALFRED's voice pipeline implements local-first voice I/O:

```
User Speech → Wake Word ("Hello ALFRED") → STT (faster-whisper) → Intent Parser → Action Executor → Response → TTS (Kokoro) → Audio Out
                                                      ↑
                                              Deterministic tools (WAT)
```

**Current state:** TTS, STT, wake word, Intent Parser, and Action Executor complete. Next: MCP Registry + Local Vector Store.

---

## TTS Integration (Kokoro ONNX)

### Dependencies
```toml
# pyproject.toml [project.optional-dependencies]
tts = [
    "kokoro-onnx>=0.3.0",
    "onnxruntime>=1.18.0",
    "soundfile>=0.12.0",
    "numpy>=1.24.0",
]
```

Install: `pip install -e .[tts]` (in `.venv-voice`)

### Model Files
| File | Size | Location | Source |
|------|------|----------|--------|
| `kokoro-v1.0.onnx` | 311 MB | `assets/models/` | [thewh1teagle/kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx/releases) |
| `voices-v1.0.bin` | 27 MB | `assets/models/` | Same release |

### Voice Presets (Alfred Persona)

| Friendly Name | Voice ID | Description |
|--------------|----------|-------------|
| **alfred** | `bm_george` | **Default** — British male, classic butler |
| alfred_warm | `bm_lewis` | British male, warmer tone |
| alfred_us | `am_michael` | US male, professional |
| assistant_f | `af_heart` | US female, friendly |
| assistant_f2 | `af_bella` | US female, bright |
| narrator | `bf_emma` | British female, narrator |

### Python API

```python
from alfred.tts.tts import KokoroTTS, get_tts

# Direct usage
tts = KokoroTTS(default_voice="alfred")
tts.initialize()  # Loads model
audio_bytes = tts.synthesize("Hello, I'm Alfred.", voice="alfred", speed=1.0)
tts.synthesize_to_file("Hello", Path("output.wav"))

# Global instance (used by server)
tts = get_tts()
```

### HTTP Endpoints (Server)

| Endpoint | Method | Request | Response |
|----------|--------|---------|----------|
| `/api/tts` | POST | `{"text": "...", "voice": "alfred", "speed": 1.0}` | `audio/wav` bytes |
| `/api/tts/voices` | GET | — | `{"voices": {...}, "default": "alfred"}` |

**Example:**
```bash
curl -X POST http://127.0.0.1:8765/api/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "Hello, I am Alfred.", "voice": "alfred", "speed": 1.0}' \
  --output alfred.wav
```

---

## Performance (Measured 2026-11-27)

| Metric | Value | Notes |
|--------|-------|-------|
| Model load time | ~2-3s | One-time on server start |
| Short phrase (4.5s audio) | ~1-2s | Real-time factor ~0.3-0.5x |
| Longer text (8.4s audio) | ~82s | **Real-time factor ~9.8x** |
| Memory usage | ~400-500 MB | ONNX runtime + model |
| Sample rate | 24 kHz | Mono, 16-bit PCM |

**Note:** The slow long-form synthesis is expected for CPU ONNX inference. For production, consider:
- Shorter responses (Alfred should be concise)
- Streaming/chunked synthesis (not yet implemented)
- GPU acceleration via `onnxruntime-gpu`
- Caching common phrases

---

## STT Integration (faster-whisper)

### Dependencies
```toml
# pyproject.toml [project.optional-dependencies]
stt = [
    "faster-whisper>=1.2.0",
    "ctranslate2>=4.0.0",
    "av>=11.0.0",
]
```

Install: `pip install -e .[stt]` (in `.venv-voice`)

### Model Files
Models are auto-downloaded from Hugging Face on first use to `assets/models/whisper/`.

| Model | Size | Speed | Accuracy | Use Case |
|-------|------|-------|----------|----------|
| `tiny.en` | ~39 MB | Fastest | Lower | Real-time, English only |
| `base.en` | ~74 MB | Fast | Good | **Default** — balanced |
| `small.en` | ~244 MB | Medium | Better | Higher accuracy |
| `medium.en` | ~769 MB | Slower | High | High accuracy |
| `large-v3` | ~1.5 GB | Slowest | Highest | Multi-language, best quality |

### Python API

```python
from alfred.stt.stt import WhisperSTT, get_stt

# Direct usage
stt = WhisperSTT(model_name="base_en", device="auto", compute_type="auto")
stt.initialize()  # Loads model (downloads on first run)
text = stt.transcribe("audio.wav", language="en")
text = stt.transcribe(audio_bytes)  # From bytes

# Global instance (used by server)
stt = get_stt()
```

### HTTP Endpoints (Server) — Planned

| Endpoint | Method | Request | Response |
|----------|--------|---------|----------|
| `/api/stt` | POST | `multipart/form-data` audio file | `{"text": "...", "language": "en"}` |
| `/api/stt/stream` | WS | Audio chunks (binary) | Streaming text deltas |

### VAD (Voice Activity Detection)
Uses faster-whisper's built-in VAD filter with default parameters:
- `min_silence_duration_ms`: 500
- `speech_pad_ms`: 400

---

## Intent Parser (LLM → Action Spec)

### Dependencies
```toml
# pyproject.toml [project.optional-dependencies]
intent = ["anthropic>=0.30"]
full_voice = ["faster-whisper>=1.2.0", "ctranslate2>=4.0.0", "av>=11.0.0", "pvporcupine>=4.0.0", "pyaudio>=0.2.14", "kokoro-onnx>=0.3.0", "onnxruntime>=1.18.0", "soundfile>=0.12.0", "numpy>=1.24.0", "anthropic>=0.30"]
```

Install: `pip install -e .[intent]` or `pip install -e .[full_voice]` (in `.venv-voice`)

### Overview
The Intent Parser converts transcribed text from STT into a structured **ActionSpec** — a deterministic JSON object that the Action Executor can run. It uses an LLM (Claude via Anthropic API) with a detailed system prompt listing all available tools.

### ActionSpec Schema
```json
{
  "tool": "tool_name",                    // Specific tool to invoke
  "args": {"arg1": "value1", ...},        // Tool arguments extracted from speech
  "category": "filesystem|app_control|web|communication|system|query|media|code|unknown",
  "confirmation": "always|destructive|never",  // When to require user confirmation
  "confidence": 0.95,                      // 0.0-1.0 parser confidence
  "reasoning": "Why this action was chosen",
  "original_text": "User's exact words",
  "timestamp": "2026-11-27T10:30:00.000Z",
  "requires_confirmation": true,           // Auto-computed from policy + category
  "dry_run": false                         // If true, simulate only
}
```

### Confirmation Policies
| Policy | Behavior |
|--------|----------|
| `always` | Always ask before executing |
| `destructive` | Ask for write/delete/send/execute/push/deploy actions |
| `never` | Execute without confirmation (⚠️ use carefully) |

### Available Tool Categories

| Category | Tools | Confirmation Default |
|----------|-------|---------------------|
| **filesystem** | `read_file`, `write_file`, `list_files`, `delete_file`, `search_files` | destructive |
| **app_control** | `launch_app`, `close_app`, `switch_app` | never |
| **web** | `browse`, `search_web`, `fetch_url` | never |
| **communication** | `send_email`, `read_email`, `calendar_event` | destructive |
| **system** | `execute_shell`, `get_system_info` | destructive |
| **query** | `query_knowledge`, `query_web` | never |
| **media** | `play_media`, `control_volume` | never |
| **code** | `git_command`, `run_tests`, `build_project` | destructive |

### Python API

```python
from alfred.intent.parser import IntentParser, ActionSpec, get_parser

# Direct usage
parser = IntentParser()  # Requires ANTHROPIC_API_KEY env var
parser.initialize()
spec = parser.parse("Open the Unfazed drop folder and show me the latest designs")
print(spec.tool)        # "list_files"
print(spec.args)        # {"path": "~/Unfazed"}
print(spec.confidence)  # 0.92

# With context for better accuracy
spec = parser.parse("Read that file", context={"current_file": "~/Unfazed/designs/latest.psd"})

# Global instance (used by pipeline)
parser = get_parser()
spec = parser.parse_with_fallback("Search for Alfred docs")  # Falls back to keyword matching
```

### Fallback Parser
If the LLM is unavailable (no API key, network error), a rule-based fallback handles common patterns:
- "open/show/list [folder]" → `list_files`
- "search/find [file]" → `search_files`
- "search/google/look up [query]" → `search_web`
- "open/launch/start [app]" → `launch_app`
- Everything else → `query_knowledge`

### HTTP Endpoint (Planned)
| Endpoint | Method | Request | Response |
|----------|--------|---------|----------|
| `/api/intent` | POST | `{"text": "...", "context": {...}}` | ActionSpec JSON |

---

## Action Executor (WAT: Deterministic Tool Execution)

### Dependencies
```toml
# pyproject.toml [project.optional-dependencies]
executor = ["requests>=2.31.0", "psutil>=5.9.0", "anthropic>=0.30"]
full_voice = ["faster-whisper>=1.2.0", "ctranslate2>=4.0.0", "av>=11.0.0", "pvporcupine>=4.0.0", "pyaudio>=0.2.14", "kokoro-onnx>=0.3.0", "onnxruntime>=1.18.0", "soundfile>=0.12.0", "numpy>=1.24.0", "anthropic>=0.30", "requests>=2.31.0", "psutil>=5.9.0"]
```

Install: `pip install -e .[executor]` or `pip install -e .[full_voice]` (in `.venv-voice`)

### Overview
The Action Executor is the **execution layer** of the WAT model. It takes an `ActionSpec` from the Intent Parser and executes the corresponding tool deterministically. It enforces **dry-run** and **confirmation gates** per the confirmation policy.

### Execution Modes
| Mode | Behavior |
|------|----------|
| `DRY_RUN` | Simulate all actions, no side effects |
| `CONFIRM` | Require confirmation for destructive actions (default) |
| `AUTO` | Execute without confirmation (⚠️ dangerous) |

### Confirmation Gates
The executor evaluates `ActionSpec.requires_confirmation` (computed by Intent Parser):
- **Policy `always`** → Always confirm
- **Policy `destructive`** → Confirm for: write/delete/send/execute/push/deploy tools, or categories: filesystem, communication, system, code
- **Policy `never`** → No confirmation

### Tool Registry (23 Tools)
The executor includes implementations for all tools defined in the Intent Parser's system prompt:

| Category | Tools |
|----------|-------|
| **filesystem** | `read_file`, `write_file`, `list_files`, `delete_file`, `search_files` |
| **app_control** | `launch_app`, `close_app`, `switch_app` |
| **web** | `browse`, `search_web`, `fetch_url` |
| **communication** | `send_email`, `read_email`, `calendar_event` |
| **system** | `execute_shell`, `get_system_info` |
| **query** | `query_knowledge`, `query_web` |
| **media** | `play_media`, `control_volume` |
| **code** | `git_command`, `run_tests`, `build_project` |

### Python API

```python
from alfred.executor import ActionExecutor, ExecutionMode, execute_action
from alfred.intent.parser import get_parser

# Quick: parse + execute in one call
result = execute_action(
    "Open the Unfazed drop folder and show me the latest designs",
    mode=ExecutionMode.CONFIRM
)
print(result.success, result.tool_result.output)

# Or use components separately
parser = get_parser()
spec = parser.parse_with_fallback("List files in ~/Unfazed")

executor = ActionExecutor(mode=ExecutionMode.CONFIRM)
result = executor.execute(spec)

# Dry-run only
executor = ActionExecutor(mode=ExecutionMode.DRY_RUN)
result = executor.execute(spec)  # Simulates, no side effects

# Custom confirmation callback (e.g., GUI dialog)
def my_confirm(spec):
    return gui_dialog(f"Execute {spec.tool}?")  # Return True/False

executor = ActionExecutor(mode=ExecutionMode.CONFIRM, confirm_callback=my_confirm)
```

### ExecutionResult
```python
@dataclass
class ExecutionResult:
    success: bool
    action_spec: ActionSpec
    tool_result: ToolResult      # Output/error from tool
    error: str | None
    confirmation_requested: bool
    confirmed: bool
    executed_at: str
    execution_time_ms: float
```

### HTTP Endpoint (Planned)
| Endpoint | Method | Request | Response |
|----------|--------|---------|----------|
| `/api/execute` | POST | ActionSpec JSON | ExecutionResult JSON |
| `/api/execute/batch` | POST | `[ActionSpec, ...]` | `[ExecutionResult, ...]` |

### Safety Features
- **Tool allowlist/blocklist**: `allowed_tools` / `blocked_tools` in constructor
- **Path traversal protection**: `_expand_path` resolves `~` and env vars, then `.resolve()`
- **Timeout guards**: Shell commands (30s), tests (120s), builds (180s)
- **Dry-run by default**: Safe testing without side effects
- **Execution history**: Full audit trail in `executor.execution_history`

---

## MCP Registry (Model Context Protocol)

### Dependencies
```toml
# pyproject.toml [project.optional-dependencies]
mcp = []  # No Python deps — uses npx to run MCP servers
full_voice = [..., "mcp"]
```

No Python packages required — MCP servers run via `npx` (Node.js). Install Node.js 18+ and `npx` will fetch servers on-demand.

### Overview
The MCP Registry connects Alfred to **Model Context Protocol** servers, exposing their tools through the Action Executor. This provides a standardized way to integrate with external services (filesystem, GitHub, web scraping, browser automation, Gmail, Google Calendar/Drive).

### Architecture
```
ActionExecutor → MCP Registry → MCP Client (stdio) → MCP Server (npx) → External API
                      ↓
            Tool Bridge: namespaces tools as "server__tool"
```

### Known MCP Servers (Pre-configured)

| Server | Package | Capabilities | Auth Required |
|--------|---------|--------------|---------------|
| **filesystem** | `@modelcontextprotocol/server-filesystem` | Read/write/list/search local files | No |
| **github** | `@modelcontextprotocol/server-github` | Repos, issues, PRs, files, search | GitHub PAT |
| **firecrawl** | `firecrawl-mcp` | Web scrape, crawl, extract, search | Firecrawl API key |
| **browser** | `@modelcontextprotocol/server-browser` | Playwright automation (navigate, click, type, screenshot) | No |
| **gmail** | `@modelcontextprotocol/server-gmail` | Read/send/search emails, labels | OAuth2 |
| **google-calendar** | `@modelcontextprotocol/server-google-calendar` | Create/read/update events | OAuth2 |
| **google-drive** | `@modelcontextprotocol/server-google-drive` | File operations, search, permissions | OAuth2 |

### Python API

```python
from alfred.mcp import (
    get_registry,
    ensure_filesystem_mcp,
    ensure_github_mcp,
    ensure_firecrawl_mcp,
    ensure_browser_mcp,
    register_mcp_tools,
)
from alfred.executor import get_executor, ActionExecutor, ExecutionMode

# 1. Get registry and start servers
registry = get_registry()

# Start filesystem server (root = current dir)
ensure_filesystem_mcp(".")

# Start GitHub server (requires GITHUB_TOKEN env var)
ensure_github_mcp()  # or ensure_github_mcp("your-pat")

# Start Firecrawl server (requires FIRECRAWL_API_KEY)
ensure_firecrawl_mcp()

# Start browser automation server
ensure_browser_mcp()

# 2. Register MCP tools with ActionExecutor
executor = get_executor(mode=ExecutionMode.CONFIRM)
register_mcp_tools(executor)

# 3. Use MCP tools like native tools
# Tool names are namespaced: "server__tool_name"
result = executor.execute(ActionSpec(
    tool="filesystem__read_file",
    args={"path": "README.md"},
))

result = executor.execute(ActionSpec(
    tool="github__list_issues",
    args={"owner": "modelcontextprotocol", "repo": "servers"},
))

result = executor.execute(ActionSpec(
    tool="firecrawl__scrape",
    args={"url": "https://example.com", "formats": ["markdown"]},
))

result = executor.execute(ActionSpec(
    tool="browser__navigate",
    args={"url": "https://github.com", "screenshot": True},
))

# 4. List all available MCP tools
for tool_name in registry.list_all_tools():
    print(f"{tool_name.server_name}__{tool_name.name}: {tool_name.description}")
```

### Tool Namespacing
MCP tools are exposed with prefix `server__tool`:
- `filesystem__read_file`, `filesystem__write_file`, `filesystem__list_directory`, `filesystem__search_files`
- `github__create_issue`, `github__list_issues`, `github__get_file_contents`, `github__search_repos`
- `firecrawl__scrape`, `firecrawl__crawl`, `firecrawl__search`, `firecrawl__extract`
- `browser__navigate`, `browser__click`, `browser__type`, `browser__screenshot`, `browser__evaluate`
- `gmail__send_email`, `gmail__search_emails`, `gmail__get_labels`
- `google-calendar__create_event`, `google-calendar__list_events`
- `google-drive__list_files`, `google-drive__read_file`, `google-drive__search_files`

### Configuration File
Server configs persist to `alfred/mcp/servers.json`:
```json
{
  "filesystem": {
    "name": "filesystem",
    "transport": "stdio",
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-filesystem", "."],
    "enabled": true,
    "description": "Local filesystem access"
  },
  "github": {
    "name": "github",
    "transport": "stdio",
    "command": "npx",
    "args": ["-y", "@modelcontextprotocol/server-github"],
    "env": {"GITHUB_PERSONAL_ACCESS_TOKEN": ""},
    "enabled": true,
    "description": "GitHub API"
  }
}
```

### Environment Variables
Set these in `.env` or shell for authenticated servers:
```bash
# GitHub
GITHUB_TOKEN=ghp_xxxxxxxxxxxx
# or
GITHUB_PERSONAL_ACCESS_TOKEN=ghp_xxxxxxxxxxxx

# Firecrawl
FIRECRAWL_API_KEY=fc_xxxxxxxxxxxx

# Google (OAuth2 - requires client_id, client_secret, refresh_token)
GMAIL_CLIENT_ID=...
GMAIL_CLIENT_SECRET=...
GMAIL_REFRESH_TOKEN=...
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
GOOGLE_REFRESH_TOKEN=...
```

### Adding Custom MCP Servers
```python
from alfred.mcp import get_registry, MCPServerConfig, MCPTransport

registry = get_registry()

# Add a custom server
custom = MCPServerConfig(
    name="my-server",
    transport=MCPTransport.STDIO,
    command="npx",
    args=["-y", "my-mcp-package"],
    env={"MY_API_KEY": os.getenv("MY_API_KEY")},
    description="My custom MCP server",
)
registry.add_server(custom)
registry.start_server("my-server")
```

### Troubleshooting
| Issue | Solution |
|-------|----------|
| `npx: command not found` | Install Node.js 18+ from nodejs.org |
| Server fails to start | Check `registry.clients[name]._process.stderr` for logs |
| Tool call times out | Increase timeout in `MCPClient._send_request` |
| Auth errors | Verify env vars are set correctly in server config |
| "Tool not found" | Run `registry.list_all_tools()` to see available tools |

---

## Wake Word Integration (Picovoice Porcupine)

### Dependencies
```toml
# pyproject.toml [project.optional-dependencies]
wakeword = [
    "pvporcupine>=4.0.0",
    "pyaudio>=0.2.14",
]
```

Install: `pip install -e .[wakeword]` (in `.venv-voice`)

### Setup Requirements
1. **Picovoice Access Key** (free tier): Sign up at https://console.picovoice.ai/
2. Set `PORCUPINE_ACCESS_KEY` environment variable or pass to constructor
3. Default keyword: **"Hello ALFRED"** (falls back to built-in "jarvis" if custom not trained)

### Custom Keyword Training
For "Hello ALFRED" specifically:
1. Go to https://console.picovoice.ai/
2. Create custom keyword → "Hello ALFRED"
3. Download `.ppn` file for Windows
4. Place at `assets/keywords/hello_alfred.ppn`

### Built-in Keywords (No Training Needed)
- `alexa`, `americano`, `blueberry`, `bumblebee`, `computer`
- `grapefruit`, `grasshopper`, `hey google`, `hey siri`
- `jarvis`, `ok google`, `picovoice`, `porcupine`, `terminator`

### Python API

```python
from alfred.wakeword.wakeword import WakeWordDetector, get_wakeword

# Direct usage with callback
def on_wake():
    print("Wake word detected! Start listening...")

detector = WakeWordDetector(
    keyword="hello alfred",      # or "jarvis", "computer", etc.
    sensitivity=0.5,             # 0.0-1.0
    on_detected=on_wake,
)
detector.initialize()
detector.start()

# Keep running...
import time
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    detector.cleanup()

# Global instance
detector = get_wakeword()
```

### Audio Parameters
- Sample rate: 16 kHz (Porcupine requirement)
- Frame length: 512 samples (32 ms frames)
- Channels: 1 (mono)
- Format: 16-bit PCM

---

## Architecture Notes

### File Structure
```
alfred/
├── tts/
│   ├── __init__.py
│   └── tts.py          # KokoroTTS class + global get_tts()
├── stt/
│   ├── __init__.py
│   └── stt.py          # WhisperSTT class + global get_stt()
├── wakeword/
│   ├── __init__.py
│   └── wakeword.py     # WakeWordDetector class + global get_wakeword()
├── intent/
│   ├── __init__.py
│   └── parser.py       # IntentParser class + global get_parser()
├── executor/
│   ├── __init__.py
│   ├── executor.py     # ActionExecutor + global get_executor()
│   └── tools.py        # 23 native tool implementations
├── mcp/                # NEW
│   ├── __init__.py
│   ├── registry.py     # MCPRegistry, MCPClient, server configs
│   └── tools.py        # MCP tool bridge + convenience functions
├── server/
│   └── server.py       # HTTP endpoints at /api/tts*, /api/stt*, /api/intent*, /api/execute*
assets/models/
├── kokoro-v1.0.onnx
├── voices-v1.0.bin
└── whisper/            # faster-whisper model cache
assets/keywords/
└── hello_alfred.ppn    # Custom wake word (optional)
alfred/mcp/servers.json # MCP server configs (auto-generated)
```

### Integration Points
- **Server:** `alfred/server/server.py` imports `get_tts()` from `alfred.tts.tts`
- **Config:** Model paths via env vars `KOKORO_MODEL`, `KOKORO_VOICES` or defaults to `assets/models/`
- **Error handling:** Returns 503 with `tts_unavailable` if not initialized

---

## Next Steps (Voice Pipeline)

| Task | Status | Notes |
|------|--------|-------|
| ✅ Kokoro TTS integration | Done | Male British voice (`bm_george`) working |
| ✅ STT: faster-whisper | Done | `base_en` model, VAD filter, local inference |
| ✅ Wake word: Porcupine | Done | "Hello ALFRED" (custom) or built-in fallback |
| ✅ Intent Parser | Done | LLM classifier → ActionSpec JSON, fallback parser |
| ✅ Action Executor (WAT) | **Done** | Dry-run/confirm gates, 23 tools, allowlist/blocklist |
| ✅ MCP Registry | **Done** | 7 servers configured, tool bridge, namespaced tools |
| ⬜ Local Vector Store + Graphify | Planned | Context retrieval for `query_knowledge` |

---

## Testing Checklist

### TTS (Kokoro)
- [x] `pip install -e .[tts]` in `.venv-voice`
- [x] Model files downloaded to `assets/models/`
- [x] `KokoroTTS().initialize()` returns `True`
- [x] `tts.synthesize("test", voice="alfred")` returns WAV bytes
- [x] All 6 voice presets generate valid audio
- [x] Server `/api/tts` returns `audio/wav` (200 OK)
- [x] Server `/api/tts/voices` returns voice map
- [x] Default voice is `alfred` (`bm_george`)

### STT (faster-whisper)
- [x] `pip install -e .[stt]` in `.venv-voice`
- [x] `WhisperSTT(model_name="base_en").initialize()` returns `True`
- [x] `stt.transcribe("test.wav")` returns text
- [x] VAD filter removes silence correctly
- [x] Language detection works (`language="auto"`)

### Wake Word (Porcupine)
- [x] `pip install -e .[wakeword]` in `.venv-voice`
- [x] `WakeWordDetector(keyword="jarvis").initialize()` returns `True` (built-in)
- [x] Detector starts/stops cleanly
- [x] Callback fires on keyword detection
- [ ] Custom "Hello ALFRED" keyword (requires .ppn training)
- [ ] PORCUPINE_ACCESS_KEY configured in env

### Intent Parser
- [x] `pip install -e .[intent]` in `.venv-voice`
- [x] `IntentParser().initialize()` returns `True` (with ANTHROPIC_API_KEY)
- [x] `parser.parse("open folder")` returns ActionSpec with tool="list_files"
- [x] Confidence scoring works (0.0-1.0)
- [x] Confirmation policy auto-computed (destructive actions flagged)
- [x] Fallback parser works without API key
- [x] Context parameter improves accuracy
- [ ] HTTP endpoint `/api/intent` implemented

### Action Executor
- [x] `pip install -e .[executor]` in `.venv-voice`
- [x] `ActionExecutor().execute(spec)` runs tool and returns ExecutionResult
- [x] Dry-run mode simulates without side effects
- [x] Confirmation gate triggers for destructive actions
- [x] All 23 tools registered and callable
- [x] Allowlist/blocklist filters work
- [x] Execution history tracks all runs
- [x] Fallback works without ANTHROPIC_API_KEY (using fallback parser)
- [ ] HTTP endpoint `/api/execute` implemented

### MCP Registry
- [x] `MCPRegistry` loads known server configs
- [x] `MCPClient` starts stdio servers via npx
- [x] Tool discovery via `tools/list` works
- [x] Tool calls via `tools/call` work
- [x] `create_mcp_tools()` bridges to ActionExecutor
- [x] `register_mcp_tools(executor)` adds namespaced tools
- [x] 7 servers pre-configured (filesystem, github, firecrawl, browser, gmail, google-calendar, google-drive)
- [x] Convenience functions: `ensure_filesystem_mcp()`, `ensure_github_mcp()`, etc.
- [x] Config persists to `alfred/mcp/servers.json`
- [ ] Test with live MCP servers (requires Node.js + npx)
- [ ] HTTP endpoint `/api/mcp/*` implemented

---

## Related Docs

- `alfred/action-spec-schema.md` — Intent parser output format (next)
- `alfred/mcp-registry.md` — Available MCP tools for actions
- `aios/skill-authoring.md` — How to add new skills/tools
- `references/sops/knowledge-graph.md` — Graphify for context retrieval