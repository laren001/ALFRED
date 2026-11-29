#!/usr/bin/env python3
"""Download Kokoro TTS model files.

Downloads from: https://github.com/thewh1teagle/kokoro-onnx/releases
"""
from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
VOICES_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"

# Default to assets/models relative to project root
PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODEL_DIR = PROJECT_ROOT / "assets" / "models"
MODEL_PATH = MODEL_DIR / "kokoro-v1.0.onnx"
VOICES_PATH = MODEL_DIR / "voices-v1.0.bin"


def download(url: str, dest: Path, label: str) -> bool:
    """Download a file with progress."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"Downloading {label}...")
    print(f"  From: {url}")
    print(f"  To:   {dest}")

    try:
        def progress(block_num, block_size, total_size):
            if total_size > 0:
                percent = min(100, (block_num * block_size * 100) // total_size)
                mb_done = (block_num * block_size) / (1024 * 1024)
                mb_total = total_size / (1024 * 1024)
                print(f"\r  Progress: {percent}% ({mb_done:.1f}/{mb_total:.1f} MB)", end="", flush=True)

        urllib.request.urlretrieve(url, dest, progress)
        print("\n  Done!")
        return True
    except Exception as e:
        print(f"\n  Failed: {e}")
        return False


def main() -> int:
    print("=" * 60)
    print("Kokoro TTS Model Downloader for ALFRED")
    print("=" * 60)
    print()

    if MODEL_PATH.exists() and VOICES_PATH.exists():
        print("Model files already exist:")
        print(f"  {MODEL_PATH} ({MODEL_PATH.stat().st_size / 1e6:.1f} MB)")
        print(f"  {VOICES_PATH} ({VOICES_PATH.stat().st_size / 1e6:.1f} MB)")
        resp = input("\nRe-download? [y/N]: ").strip().lower()
        if resp != 'y':
            print("Skipping download.")
            return 0

    ok = True
    ok &= download(MODEL_URL, MODEL_PATH, "Kokoro model (onnx)")
    print()
    ok &= download(VOICES_URL, VOICES_PATH, "Voice embeddings (bin)")
    print()

    if ok:
        print("=" * 60)
        print("Success! Model files downloaded to:")
        print(f"  {MODEL_DIR}")
        print()
        print("Install TTS dependencies:")
        print("  pip install -e .[tts]")
        print()
        print("Then run the server:")
        print("  python -m alfred.server")
        print("=" * 60)
        return 0
    else:
        print("Download failed. You can also manually download from:")
        print("  https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0")
        return 1


if __name__ == "__main__":
    sys.exit(main())