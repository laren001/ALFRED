# Session Progress — ALFRED Voice Pipeline

**Date:** 2026-11-29  
**Session Focus:** Complete MCP Registry (7 servers, tool bridge, ActionExecutor integration) for ALFRED

---

## ✅ Completed This Session

### 1. Installed STT + Wake Word Dependencies
- **Environment:** `.venv-voice` (dedicated Python env for voice components)
- **Packages installed:**
  - `faster-whisper==1.2.1` — Local Whisper inference via CTranslate2
  - `ctranslate2==4.9.1` — Optimized inference engine
  - `av==19.0.2` — Audio/video decoding
  - `pvporcupine==4.0.3` — Picovoice Porcupine wake word engine
  - `pyaudio==0.2.14` — Audio I/O for wake word detection
- **Note:** `webrtcvad` failed to build (requires MSVC), omitted — not strictly needed since faster-whisper has built-in VAD

### 2. Created STT Module (`alfred/stt/`)
| File | Purpose |
|------|---------|
| `alfred/stt/__init__.py` | Exports `WhisperSTT`, `get_stt`, `reset_stt` |
| `alfred/stt/stt.py` | Core `WhisperSTT` class with: |
| | - Model selection: `tiny.en` → `large-v3-turbo` |
| | - Auto device detection (CUDA/CPU) |
| | - Auto compute type (float16/int8) |
| | - VAD filter with sensible defaults |
| | - `transcribe()` accepting bytes, file path, or file-like |
| | - Global instance pattern (`get_stt()`) for server integration |

**Default config:** `base_en` model, `auto` device, `auto` compute type, English language

### 3. Created Wake Word Module (`alfred/wakeword/`)
| File | Purpose |
|------|---------|
| `alfred/wakeword/__init__.py` | Exports `WakeWordDetector`, `get_wakeword`, `reset_wakeword` |
| `alfred/wakeword/wakeword.py` | Core `WakeWordDetector` class with: |
| | - Porcupine integration with access key from env |
| | - Built-in keyword support (14 keywords: `jarvis`, `computer`, `hey google`, etc.) |
| | - Custom keyword support via `.ppn` files (for "Hello ALFRED") |
| | - Background thread with PyAudio (16kHz, 512-frame chunks) |
| | - Callback on detection |
| | - Context manager support (`with` statement) |
| | - Global instance pattern (`get_wakeword()`) |

**Default keyword:** "hello alfred" (falls back to "jarvis" if custom `.ppn` not found)

### 4. Created Intent Parser Module (`alfred/intent/`)
| File | Purpose |
|------|---------|
| `alfred/intent/__init__.py` | Exports `IntentParser`, `ActionSpec`, `get_parser`, `reset_parser` |
| `alfred/intent/parser.py` | Core `IntentParser` class with: |
| | - LLM-based classification (Anthropic Claude) |
| | - Structured `ActionSpec` output: `{tool, args, category, confirmation, confidence, reasoning}` |
| | - 8 tool categories, 23+ tools defined in system prompt |
| | - Confirmation policies: `always`, `destructive`, `never` |
| | - Rule-based fallback parser (no API key needed) |
| | - Context-aware parsing for better accuracy |
| | - Global instance pattern (`get_parser()`) |

**Default model:** `claude-3-5-haiku-20241022`, temperature 0.0 for determinism

### 5. Updated `pyproject.toml` with New Optional Dependencies
```toml
stt = ["faster-whisper>=1.2.0", "ctranslate2>=4.0.0", "av>=11.0.0"]
wakeword = ["pvporcupine>=4.0.0", "pyaudio>=0.2.14"]
intent = ["anthropic>=0.30"]
voice = ["faster-whisper>=1.2.0", "ctranslate2>=4.0.0", "av>=11.0.0", "pvporcupine>=4.0.0", "pyaudio>=0.2.14", "kokoro-onnx>=0.3.0", "onnxruntime>=1.18.0", "soundfile>=0.12.0", "numpy>=1.24.0"]
full_voice = ["faster-whisper>=1.2.0", "ctranslate2>=4.0.0", "av>=11.0.0", "pvporcupine>=4.0.0", "pyaudio>=0.2.14", "kokoro-onnx>=0.3.0", "onnxruntime>=1.18.0", "soundfile>=0.12.0", "numpy>=1.24.0", "anthropic>=0.30"]
```

### 6. Updated Documentation (`wiki/alfred/voice-pipeline.md`)
- **Status line:** Now shows TTS ✅, STT ✅, Wake Word ✅, Intent Parser ✅
- **Added Intent Parser section:** Dependencies, ActionSpec schema, confirmation policies, tool categories table, Python API, fallback parser, HTTP endpoint (planned)
- **Updated File Structure** to include `stt/`, `wakeword/`, `intent/`, `assets/keywords/`
- **Updated Next Steps table:** Intent Parser now ✅ Done
- **Expanded Testing Checklist:** Added Intent Parser section

### 7. Updated Progress Tracker (`installed-skills.md`)
- Added Intent Parser to "Next Steps" ✅ list
- Updated ALFRED Product Progress table:
  - Kokoro TTS: ✅ Done
  - STT (Whisper): ✅ Done (faster-whisper, base_en, VAD)
  - Wake word: ✅ Done (pvporcupine, "Hello ALFRED" / jarvis fallback)
  - Intent parser: ✅ Done (Anthropic LLM → ActionSpec JSON, fallback)
  - Action executor: ⬜ Next

### 8. Created Action Executor Module (`alfred/executor/`)
| File | Purpose |
|------|---------|
| `alfred/executor/__init__.py` | Exports `ActionExecutor`, `ExecutionMode`, `ExecutionResult`, `get_executor`, `reset_executor`, `execute_action`, `ToolResult`, `get_tool`, `list_tools` |
| `alfred/executor/executor.py` | Core `ActionExecutor` class with: |
| | - 3 execution modes: `DRY_RUN`, `CONFIRM`, `AUTO` |
| | - Confirmation gates per ActionSpec policy |
| | - Allowlist/blocklist for tool access control |
| | - Execution history (audit trail) |
| | - Global instance pattern (`get_executor()`) |
| | - Convenience `execute_action(text)` for parse+execute |
| `alfred/executor/tools.py` | 23 deterministic tool implementations: |
| | **Filesystem:** `read_file`, `write_file`, `list_files`, `delete_file`, `search_files` |
| | **App Control:** `launch_app`, `close_app`, `switch_app` |
| | **Web:** `browse`, `search_web`, `fetch_url` |
| | **Communication:** `send_email`, `read_email`, `calendar_event` |
| | **System:** `execute_shell`, `get_system_info` |
| | **Query:** `query_knowledge`, `query_web` |
| | **Media:** `play_media`, `control_volume` |
| | **Code:** `git_command`, `run_tests`, `build_project` |

### 9. Updated `pyproject.toml` with Executor Dependencies
```toml
executor = ["requests>=2.31.0", "psutil>=5.9.0", "anthropic>=0.30"]
full_voice = [..., "requests>=2.31.0", "psutil>=5.9.0"]
```

### 10. Updated Documentation (`wiki/alfred/voice-pipeline.md`)
- **Status line:** Now shows all 5 components ✅ (TTS, STT, Wake Word, Intent Parser, Action Executor)
- **Added Action Executor section:** Dependencies, execution modes, confirmation gates, 23 tool registry, Python API, safety features
- **Updated File Structure** to include `executor/` with `executor.py` and `tools.py`
- **Updated Next Steps table:** Action Executor now ✅ Done
- **Expanded Testing Checklist:** Added Action Executor section

### 11. Created MCP Registry Module (`alfred/mcp/`)
| File | Purpose |
|------|---------|
| `alfred/mcp/__init__.py` | Exports registry, client, tools, convenience functions |
| `alfred/mcp/registry.py` | `MCPRegistry`, `MCPClient`, `MCPServerConfig`, 7 pre-configured servers |
| `alfred/mcp/tools.py` | `MCPToolWrapper`, `create_mcp_tools()`, `register_mcp_tools()`, convenience functions |

**Pre-configured MCP Servers (7):**
- **filesystem** — `@modelcontextprotocol/server-filesystem` (read/write/list/search local files)
- **github** — `@modelcontextprotocol/server-github` (repos, issues, PRs, files)
- **firecrawl** — `firecrawl-mcp` (web scrape, crawl, extract, search)
- **browser** — `@modelcontextprotocol/server-browser` (Playwright automation)
- **gmail** — `@modelcontextprotocol/server-gmail` (read/send/search emails)
- **google-calendar** — `@modelcontextprotocol/server-google-calendar` (calendar events)
- **google-drive** — `@modelcontextprotocol/server-google-drive` (Drive files)

**Key Features:**
- Stdio transport via `npx` (no Python deps)
- Auto tool discovery via MCP `tools/list`
- Namespaced tool names: `server__tool` (e.g., `filesystem__read_file`)
- Config persists to `alfred/mcp/servers.json`
- Env var authentication for secured servers
- Convenience functions: `ensure_filesystem_mcp()`, `ensure_github_mcp()`, etc.
- Bridge to ActionExecutor via `register_mcp_tools(executor)`

### 12. Updated `pyproject.toml` with MCP Dependencies
```toml
mcp = []  # No Python deps — uses npx to run MCP servers
full_voice = [..., "mcp"]
```

### 13. Updated Documentation (`wiki/alfred/voice-pipeline.md`)
- **Status line:** Now shows 6/7 components ✅ (added MCP Registry)
- **Added MCP Registry section:** Dependencies, architecture, 7 servers table, Python API, tool namespacing, config file, env vars, troubleshooting
- **Updated File Structure** to include `mcp/` with `registry.py` and `tools.py`
- **Updated Next Steps table:** MCP Registry now ✅ Done
- **Expanded Testing Checklist:** Added MCP Registry section

---

## 📁 File Structure Created

```
alfred/
├── stt/
│   ├── __init__.py
│   └── stt.py          # WhisperSTT class
├── wakeword/
│   ├── __init__.py
│   └── wakeword.py     # WakeWordDetector class
├── intent/
│   ├── __init__.py
│   └── parser.py       # IntentParser + ActionSpec
├── executor/
│   ├── __init__.py
│   ├── executor.py     # ActionExecutor class
│   └── tools.py        # 23 native tool implementations
├── mcp/                # NEW
│   ├── __init__.py
│   ├── registry.py     # MCPRegistry, MCPClient, server configs
│   └── tools.py        # MCP tool bridge + convenience functions
├── tts/                # (pre-existing)
│   ├── __init__.py
│   └── tts.py          # KokoroTTS class
├── server/             # (pre-existing)
│   └── server.py       # HTTP endpoints for TTS
wiki/
└── alfred/
    └── voice-pipeline.md   # Complete voice pipeline docs
assets/models/
├── kokoro-v1.0.onnx        # 311 MB (pre-existing)
├── voices-v1.0.bin         # 27 MB (pre-existing)
└── whisper/                # faster-whisper cache (base_en downloaded)
assets/keywords/
└── hello_alfred.ppn        # Custom wake word (to be trained)
alfred/mcp/servers.json     # MCP server configs (auto-generated)
```

---

## 🔧 Next Steps (Priority Order)

1. **Test Wake Word** — Requires `PORCUPINE_ACCESS_KEY` env var (free at console.picovoice.ai)
2. **Train custom "Hello ALFRED" keyword** — Generate `.ppn` at Picovoice Console, place at `assets/keywords/hello_alfred.ppn`
3. **Test MCP Servers live** — Requires Node.js 18+ and npx; set API keys (GITHUB_TOKEN, FIRECRAWL_API_KEY, etc.)
4. **Local Vector Store + Graphify** — Context retrieval for `query_knowledge` tool
5. **Voice Pipeline Integration** — Wire wake word → STT → Intent Parser → Action Executor → TTS end-to-end

---

## ⚠️ Known Items Needing Attention

| Item | Status | Action |
|------|--------|--------|
| `PORCUPINE_ACCESS_KEY` | Not set | Add to `.env` or environment |
| Custom "Hello ALFRED" `.ppn` | Not trained | Train at Picovoice Console |
| `webrtcvad` | Build failed (MSVC) | Optional — faster-whisper VAD works |
| Hyperframes marketplace | Incomplete clone | Clean up: `rm -rf ~/.claude/plugins/marketplaces/heygen-com-hyperframes` |
| `ANTHROPIC_API_KEY` | Not set | Required for LLM intent parsing (fallback works without) |
| Node.js / npx | Not verified | Required for MCP servers (install from nodejs.org) |
| `GITHUB_TOKEN` | Not set | Required for GitHub MCP server |
| `FIRECRAWL_API_KEY` | Not set | Required for Firecrawl MCP server |
| Google OAuth2 creds | Not set | Required for Gmail/Calendar/Drive MCP servers |

---

## 📝 Verification Commands

```bash
# Test STT (model downloaded ✅)
cd C:\Users\USERSPC\Desktop\ALFRED
.venv-voice\Scripts\python.exe -c "
from alfred.stt.stt import WhisperSTT
stt = WhisperSTT(model_name='base_en')
print('STT init:', stt.initialize())
print('Error:', stt.error)
"

# Test Wake Word (requires PORCUPINE_ACCESS_KEY)
.venv-voice\Scripts\python.exe -c "
import os
os.environ['PORCUPINE_ACCESS_KEY'] = 'your-key-here'
from alfred.wakeword.wakeword import WakeWordDetector
detector = WakeWordDetector(keyword='jarvis')  # built-in fallback
print('WakeWord init:', detector.initialize())
print('Error:', detector.error)
detector.cleanup()
"

# Test TTS (already verified)
.venv-voice\Scripts\python.exe -c "
from alfred.tts.tts import KokoroTTS
tts = KokoroTTS()
print('TTS init:', tts.initialize())
audio = tts.synthesize('Hello, I am Alfred.', voice='alfred')
print('Audio bytes:', len(audio) if audio else 'FAILED')
"

# Test Intent Parser (fallback - no API key needed)
.venv-voice\Scripts\python.exe -c "
from alfred.intent.parser import IntentParser
parser = IntentParser()
spec = parser._fallback_parse('Open the Unfazed drop folder')
print(f'Tool: {spec.tool}')
print(f'Args: {spec.args}')
print(f'Category: {spec.category}')
print(f'Confidence: {spec.confidence}')
"

# Test Action Executor (fallback - no API key needed)
.venv-voice\Scripts\python.exe -c "
from alfred.executor import ActionExecutor, ExecutionMode, execute_action
from alfred.intent.parser import IntentParser

# Test 1: Direct executor with fallback parser
parser = IntentParser()
spec = parser._fallback_parse('List files in current directory')
print('ActionSpec:', spec.tool, spec.args)

executor = ActionExecutor(mode=ExecutionMode.DRY_RUN)
result = executor.execute(spec)
print('Success:', result.success)
print('Output:', result.tool_result.output if result.tool_result else result.error)
print('Dry run:', result.tool_result.dry_run if result.tool_result else 'N/A')

# Test 2: Convenience function (parse + execute)
result2 = execute_action('Show me system info', mode=ExecutionMode.DRY_RUN)
print('\\nConvenience result:', result2.success, result2.tool_result.output if result2.tool_result else result2.error)
"

# Test MCP Registry (requires Node.js + npx)
.venv-voice\Scripts\python.exe -c "
from alfred.mcp import get_registry, ensure_filesystem_mcp

registry = get_registry()

# List pre-configured servers
print('Pre-configured servers:')
for name, config in registry.list_servers():
    print(f'  {name}: {config.description}')

# Test filesystem server (requires npx)
print('\nStarting filesystem MCP server...')
success = ensure_filesystem_mcp('.')
print(f'Filesystem server started: {success}')

if success:
    tools = registry.list_all_tools()
    print(f'Discovered {len(tools)} tools:')
    for t in tools[:5]:
        print(f'  {t.server_name}__{t.name}: {t.description}')
    
    # Test a tool call (dry run via bridge)
    from alfred.mcp.tools import create_mcp_tools
    mcp_tools = create_mcp_tools(registry)
    if 'filesystem__read_file' in mcp_tools:
        result = mcp_tools['filesystem__read_file']({'path': 'pyproject.toml'}, dry_run=True)
        print(f'\nDry-run read_file: {result.success} - {result.output}')
    
    registry.stop_server('filesystem')
"
```

---

## 🎯 Session Summary

**Voice pipeline now has 6/7 core components complete:**
1. ✅ **TTS (Kokoro ONNX)** — British male voice, 6 presets, HTTP API
2. ✅ **STT (faster-whisper)** — Local, VAD, multiple model sizes, `base_en` downloaded
3. ✅ **Wake Word (Porcupine)** — "Hello ALFRED" / built-in fallback, background thread
4. ✅ **Intent Parser** — LLM classifier → ActionSpec JSON, rule-based fallback
5. ✅ **Action Executor** — WAT model, 23 native tools, dry-run/confirm gates, allowlist/blocklist
6. ✅ **MCP Registry** — 7 servers configured, stdio transport, tool bridge, namespaced tools

**Ready for:** Local Vector Store + Graphify → End-to-end pipeline integration

**Estimated next milestone:** Vector Store + End-to-end integration (2-3 sessions)