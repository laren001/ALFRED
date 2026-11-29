"""Wake word detection for Alfred using Picovoice Porcupine.

Detects "Hello ALFRED" (or custom keyword) to activate voice pipeline.
Requires Picovoice access key (free tier: https://console.picovoice.ai/)
"""

from __future__ import annotations

import os
import struct
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import pyaudio

try:
    import pvporcupine
    PORCUPINE_AVAILABLE = True
except ImportError:
    PORCUPINE_AVAILABLE = False
    pvporcupine = None


class WakeWordDetector:
    """Wake word detector using Porcupine.

    Listens for a keyword (default: "Hello ALFRED") and triggers a callback.
    Runs in a background thread with PyAudio.
    """

    def __init__(
        self,
        access_key: Optional[str] = None,
        keyword: str = "hello alfred",
        sensitivity: float = 0.5,
        on_detected: Optional[Callable[[], None]] = None,
        input_device_index: Optional[int] = None,
    ) -> None:
        """Initialize wake word detector.

        Args:
            access_key: Picovoice access key (or set PORCUPINE_ACCESS_KEY env var)
            keyword: Wake phrase to detect (case-insensitive)
            sensitivity: Detection sensitivity 0.0-1.0 (higher = more sensitive)
            on_detected: Callback function when wake word is detected
            input_device_index: PyAudio input device index (None = default)
        """
        self.access_key = access_key or os.getenv("PORCUPINE_ACCESS_KEY")
        self.keyword = keyword.lower()
        self.sensitivity = sensitivity
        self.on_detected = on_detected
        self.input_device_index = input_device_index

        self._porcupine = None
        self._audio_stream = None
        self._pa = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._ready = False
        self._init_error: Optional[str] = None

        # Audio parameters (Porcupine requirements)
        self._sample_rate = 16000
        self._frame_length = 512  # Porcupine processes 512 samples at a time

    def initialize(self) -> bool:
        """Initialize Porcupine and audio. Returns True on success."""
        if not PORCUPINE_AVAILABLE:
            self._init_error = "pvporcupine not installed. Run: pip install pvporcupine pyaudio"
            return False

        if not self.access_key:
            self._init_error = (
                "Picovoice access key required. Get one free at https://console.picovoice.ai/ "
                "and set PORCUPINE_ACCESS_KEY env var or pass access_key parameter."
            )
            return False

        try:
            # Create Porcupine instance with built-in keyword or custom
            # Built-in keywords: "alexa", "americano", "blueberry", "bumblebee",
            # "computer", "grapefruit", "grasshopper", "hey google", "hey siri",
            # "jarvis", "ok google", "picovoice", "porcupine", "terminator"
            builtin_keywords = [
                "alexa", "americano", "blueberry", "bumblebee", "computer",
                "grapefruit", "grasshopper", "hey google", "hey siri",
                "jarvis", "ok google", "picovoice", "porcupine", "terminator"
            ]

            if self.keyword in builtin_keywords:
                self._porcupine = pvporcupine.create(
                    access_key=self.access_key,
                    keywords=[self.keyword],
                    sensitivities=[self.sensitivity],
                )
            else:
                # For custom keywords, need .ppn file from Picovoice Console
                # This is a placeholder - custom keywords require training
                pkg_root = Path(__file__).resolve().parent.parent.parent
                keyword_path = pkg_root / "assets" / "keywords" / f"{self.keyword.replace(' ', '_')}.ppn"
                if keyword_path.exists():
                    self._porcupine = pvporcupine.create(
                        access_key=self.access_key,
                        keyword_paths=[str(keyword_path)],
                        sensitivities=[self.sensitivity],
                    )
                else:
                    # Fallback to "jarvis" as closest built-in
                    print(f"[WakeWord] Custom keyword '{self.keyword}' not found, using 'jarvis' as fallback")
                    print(f"[WakeWord] Train custom keyword at https://console.picovoice.ai/ and place .ppn at {keyword_path}")
                    self._porcupine = pvporcupine.create(
                        access_key=self.access_key,
                        keywords=["jarvis"],
                        sensitivities=[self.sensitivity],
                    )

            # Initialize PyAudio
            self._pa = pyaudio.PyAudio()
            self._audio_stream = self._pa.open(
                rate=self._sample_rate,
                channels=1,
                format=pyaudio.paInt16,
                input=True,
                input_device_index=self.input_device_index,
                frames_per_buffer=self._frame_length,
            )

            self._ready = True
            self._init_error = None
            return True

        except Exception as e:
            self._init_error = f"Failed to initialize wake word detector: {e}"
            return False

    @property
    def ready(self) -> bool:
        return self._ready

    @property
    def error(self) -> Optional[str]:
        return self._init_error

    @property
    def sample_rate(self) -> int:
        return self._sample_rate

    @property
    def frame_length(self) -> int:
        return self._frame_length

    def start(self) -> bool:
        """Start listening for wake word in background thread."""
        if not self._ready or self._running:
            return False

        self._running = True
        self._thread = threading.Thread(target=self._listen_loop, daemon=True)
        self._thread.start()
        return True

    def stop(self) -> None:
        """Stop listening."""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)

    def _listen_loop(self) -> None:
        """Main audio processing loop."""
        while self._running:
            try:
                # Read audio frame
                pcm_data = self._audio_stream.read(self._frame_length, exception_on_overflow=False)
                pcm = struct.unpack_from("h" * self._frame_length, pcm_data)

                # Process with Porcupine
                keyword_index = self._porcupine.process(pcm)

                if keyword_index >= 0:
                    print(f"[WakeWord] Detected: {self.keyword}")
                    if self.on_detected:
                        try:
                            self.on_detected()
                        except Exception as e:
                            print(f"[WakeWord] Callback error: {e}")

            except Exception as e:
                print(f"[WakeWord] Listen loop error: {e}")
                time.sleep(0.1)

    def cleanup(self) -> None:
        """Clean up resources."""
        self.stop()
        if self._audio_stream:
            self._audio_stream.close()
            self._audio_stream = None
        if self._pa:
            self._pa.terminate()
            self._pa = None
        if self._porcupine:
            self._porcupine.delete()
            self._porcupine = None
        self._ready = False

    def __enter__(self):
        self.initialize()
        self.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.cleanup()


# Global instance
_wakeword_instance: Optional[WakeWordDetector] = None


def get_wakeword() -> WakeWordDetector:
    """Get or create the global wake word detector instance."""
    global _wakeword_instance
    if _wakeword_instance is None:
        _wakeword_instance = WakeWordDetector()
        _wakeword_instance.initialize()
    return _wakeword_instance


def reset_wakeword() -> None:
    """Reset the global wake word detector instance."""
    global _wakeword_instance
    if _wakeword_instance:
        _wakeword_instance.cleanup()
    _wakeword_instance = None