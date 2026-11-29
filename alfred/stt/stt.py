"""Speech-to-Text integration for Alfred using faster-whisper.

Local Whisper inference optimized with CTranslate2 for CPU/GPU.
Model files: download from Hugging Face (auto-downloaded on first use)
- tiny, base, small, medium, large-v3, etc.
"""

from __future__ import annotations

import os
import io
import wave
import tempfile
from pathlib import Path
from typing import Optional, BinaryIO

try:
    from faster_whisper import WhisperModel
    FASTER_WHISPER_AVAILABLE = True
except ImportError:
    FASTER_WHISPER_AVAILABLE = False
    WhisperModel = None


class WhisperSTT:
    """Local Whisper STT engine using faster-whisper (CTranslate2 backend)."""

    # Available models: tiny, base, small, medium, large-v3, large-v3-turbo
    # For real-time: tiny.en or base.en (English-only, faster)
    # For accuracy: small, medium, large-v3
    MODELS = {
        "tiny": "tiny",
        "tiny_en": "tiny.en",
        "base": "base",
        "base_en": "base.en",
        "small": "small",
        "small_en": "small.en",
        "medium": "medium",
        "medium_en": "medium.en",
        "large_v3": "large-v3",
        "large_v3_turbo": "large-v3-turbo",
    }

    def __init__(
        self,
        model_name: str = "base_en",
        device: str = "auto",          # "auto", "cpu", "cuda"
        compute_type: str = "auto",    # "auto", "int8", "int8_float16", "float16", "float32"
        download_root: Optional[str] = None,
        language: str = "en",
    ) -> None:
        self.model_name = self.MODELS.get(model_name, model_name)
        self.device = device
        self.compute_type = compute_type
        self.language = language
        self._model: Optional[WhisperModel] = None
        self._ready = False
        self._init_error: Optional[str] = None

        # Default cache directory
        pkg_root = Path(__file__).resolve().parent.parent.parent
        default_cache = pkg_root / "assets" / "models" / "whisper"
        self._download_root = download_root or os.getenv("WHISPER_CACHE", str(default_cache))

    def initialize(self) -> bool:
        """Load the Whisper model. Returns True on success."""
        if not FASTER_WHISPER_AVAILABLE:
            self._init_error = "faster-whisper not installed. Run: pip install faster-whisper"
            return False

        try:
            # Auto-detect device and compute type
            if self.device == "auto":
                import torch
                self.device = "cuda" if torch.cuda.is_available() else "cpu"
            if self.compute_type == "auto":
                self.compute_type = "float16" if self.device == "cuda" else "int8"

            self._model = WhisperModel(
                self.model_name,
                device=self.device,
                compute_type=self.compute_type,
                download_root=self._download_root,
            )
            self._ready = True
            self._init_error = None
            return True
        except Exception as e:
            self._init_error = f"Failed to initialize Whisper: {e}"
            return False

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def error(self) -> Optional[str]:
        return self._init_error

    def transcribe(
        self,
        audio_input: bytes | BinaryIO | Path | str,
        language: Optional[str] = None,
        vad_filter: bool = True,
        vad_parameters: Optional[dict] = None,
    ) -> Optional[str]:
        """Transcribe audio to text.

        Args:
            audio_input: Audio as bytes, file-like object, or path to audio file
            language: Language code (e.g., 'en', 'auto' for auto-detect)
            vad_filter: Use Voice Activity Detection to filter silence
            vad_parameters: VAD parameters dict (min_silence_duration_ms, etc.)

        Returns:
            Transcribed text or None on failure
        """
        if not self._ready or self._model is None:
            return None

        lang = language or self.language
        if lang == "auto":
            lang = None  # Let Whisper auto-detect

        # Default VAD parameters for cleaner transcripts
        if vad_parameters is None:
            vad_parameters = {
                "min_silence_duration_ms": 500,
                "speech_pad_ms": 400,
            }

        try:
            # Handle different input types
            if isinstance(audio_input, (str, Path)):
                audio_path = str(audio_input)
            elif isinstance(audio_input, bytes):
                # Write bytes to temp file
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp.write(audio_input)
                    audio_path = tmp.name
            else:
                # Assume file-like object
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                    tmp.write(audio_input.read())
                    audio_path = tmp.name

            segments, info = self._model.transcribe(
                audio_path,
                language=lang,
                vad_filter=vad_filter,
                vad_parameters=vad_parameters,
                beam_size=5,
                best_of=5,
                temperature=0.0,
            )

            # Collect all segments
            text_parts = []
            for segment in segments:
                text_parts.append(segment.text.strip())

            full_text = " ".join(text_parts).strip()

            # Clean up temp file if we created one
            if not isinstance(audio_input, (str, Path)):
                try:
                    os.unlink(audio_path)
                except OSError:
                    pass

            return full_text if full_text else None

        except Exception as e:
            print(f"[STT] Transcription failed: {e}")
            return None

    def transcribe_streaming(
        self,
        audio_chunks: list[bytes],
        sample_rate: int = 16000,
        language: Optional[str] = None,
    ) -> Optional[str]:
        """Transcribe a list of audio chunks (for streaming/real-time use).

        Note: faster-whisper doesn't natively support streaming.
        This concatenates chunks and transcribes as one.
        For true streaming, consider whisper.cpp with streaming mode.
        """
        # Concatenate chunks
        combined = b"".join(audio_chunks)
        return self.transcribe(combined, language=language)

    def get_available_models(self) -> dict[str, str]:
        """Return mapping of friendly names to model IDs."""
        return self.MODELS.copy()


# Global instance for the server
_stt_instance: Optional[WhisperSTT] = None


def get_stt() -> WhisperSTT:
    """Get or create the global STT instance."""
    global _stt_instance
    if _stt_instance is None:
        _stt_instance = WhisperSTT()
        _stt_instance.initialize()
    return _stt_instance


def reset_stt() -> None:
    """Reset the global STT instance (for testing/config changes)."""
    global _stt_instance
    _stt_instance = None