"""Load KEY=VALUE pairs from a .env file into os.environ (no dependencies).

Looks in the current folder, then the project root. Real environment variables win,
so a value you export in the terminal overrides the file. Never prints values.
"""
from __future__ import annotations

import os
from pathlib import Path


def load_env(path: str | None = None) -> list[str]:
    candidates = [Path(path)] if path else [Path.cwd() / ".env", Path(__file__).resolve().parent.parent / ".env"]
    loaded: list[str] = []
    for f in candidates:
        if not f.is_file():
            continue
        try:
            lines = f.read_text(encoding="utf-8-sig").splitlines()
        except OSError:
            continue
        for line in lines:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip().removeprefix("export ").strip(), val.strip()
            if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
                val = val[1:-1]
            if key and val and key not in os.environ:
                os.environ[key] = val
                loaded.append(key)
        break  # first .env found wins
    return loaded
