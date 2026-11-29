"""Kokoro TTS integration for Alfred.

Uses kokoro-onnx for fast, local inference without PyTorch.
Model files: download from https://github.com/thewh1teagle/kokoro-onnx/releases
- kokoro-v1.0.onnx (model)
- voices-v1.0.bin (voice embeddings)
"""
from __future__ import annotations

import os
import wave
import io
from pathlib import Path
from typing import Optional

try:
    from kokoro_onnx import Kokoro
    import soundfile as sf
    import numpy as np
    KOKORO_AVAILABLE = True
except ImportError:
    KOKORO_AVAILABLE = False
    Kokoro = None
    sf = None
    np = None


class KokoroTTS:
    """Local Kokoro TTS engine using ONNX runtime."""

    # Voice presets for different "Alfred" vibes
    VOICES = {
        "alfred": "bm_george",      # British male - classic butler
        "alfred_us": "am_michael",  # US male - professional
        "alfred_warm": "bm_lewis",  # British male - warmer
        "assistant_f": "af_heart",  # US female - friendly
        "assistant_f2": "af_bella", # US female - bright
        "narrator": "bf_emma",      # British female - narrator
    }

    def __init__(
        self,
        model_path: Optional[str] = None,
        voices_path: Optional[str] = None,
        default_voice: str = "alfred",
    ) -> None:
        self.default_voice = default_voice
        self._kokoro: Optional[Kokoro] = None
        # Default to assets/models relative to this file's package root
        pkg_root = Path(__file__).resolve().parent.parent.parent
        default_model = pkg_root / "assets" / "models" / "kokoro-v1.0.onnx"
        default_voices = pkg_root / "assets" / "models" / "voices-v1.0.bin"
        self._model_path = model_path or os.getenv("KOKORO_MODEL", str(default_model))
        self._voices_path = voices_path or os.getenv("KOKORO_VOICES", str(default_voices))
        self._ready = False
        self._init_error: Optional[str] = None

    def initialize(self) -> bool:
        """Load the Kokoro model. Returns True on success."""
        if not KOKORO_AVAILABLE:
            self._init_error = "kokoro-onnx not installed. Run: pip install kokoro-onnx onnxruntime soundfile numpy"
            return False

        model_file = Path(self._model_path)
        voices_file = Path(self._voices_path)

        if not model_file.exists():
            self._init_error = f"Model not found: {model_file}. Download from https://github.com/thewh1teagle/kokoro-onnx/releases"
            return False
        if not voices_file.exists():
            self._init_error = f"Voices not found: {voices_file}. Download from https://github.com/thewh1teagle/kokoro-onnx/releases"
            return False

        try:
            self._kokoro = Kokoro(str(model_file), str(voices_file))
            self._ready = True
            self._init_error = None
            return True
        except Exception as e:
            self._init_error = f"Failed to initialize Kokoro: {e}"
            return False

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def error(self) -> Optional[str]:
        return self._init_error

    def synthesize(
        self,
        text: str,
        voice: Optional[str] = None,
        speed: float = 1.0,
        lang: str = "en-us",
    ) -> Optional[bytes]:
        """Synthesize text to WAV audio bytes. Returns None on failure."""
        if not self._ready or self._kokoro is None:
            return None

        voice_key = voice or self.default_voice
        voice_id = self.VOICES.get(voice_key, voice_key)

        try:
            samples, sample_rate = self._kokoro.create(
                text, voice=voice_id, speed=speed, lang=lang
            )
            # Convert to WAV bytes
            buffer = io.BytesIO()
            sf.write(buffer, samples, sample_rate, format="WAV")
            return buffer.getvalue()
        except Exception as e:
            print(f"[TTS] Synthesis failed: {e}")
            return None

    def synthesize_to_file(
        self,
        text: str,
        output_path: Path,
        voice: Optional[str] = None,
        speed: float = 1.0,
        lang: str = "en-us",
    ) -> bool:
        """Synthesize text directly to a WAV file."""
        audio_bytes = self.synthesize(text, voice, speed, lang)
        if audio_bytes is None:
            return False
        try:
            output_path.write_bytes(audio_bytes)
            return True
        except Exception as e:
            print(f"[TTS] File write failed: {e}")
            return False

    def get_available_voices(self) -> dict[str, str]:
        """Return mapping of friendly names to voice IDs."""
        return self.VOICES.copy()


# Global instance for the server
_tts_instance: Optional[KokoroTTS] = None


def get_tts() -> KokoroTTS:
    """Get or create the global TTS instance."""
    global _tts_instance
    if _tts_instance is None:
        _tts_instance = KokoroTTS()
        _tts_instance.initialize()
    return _tts_instance


def reset_tts() -> None:
    """Reset the global TTS instance (for testing/config changes)."""
    global _tts_instance
    _tts_instance = None