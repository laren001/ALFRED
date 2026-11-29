"""Speech-to-Text module for Alfred using faster-whisper."""

from .stt import WhisperSTT, get_stt, reset_stt

__all__ = ["WhisperSTT", "get_stt", "reset_stt"]