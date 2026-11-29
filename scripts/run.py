#!/usr/bin/env python3
"""Entry point to run the Alfred server from the scripts directory."""
import sys
from pathlib import Path

# Ensure project root is on sys.path so 'alfred' package is importable
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from alfred.server import main

if __name__ == "__main__":
    main()