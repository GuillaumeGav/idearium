"""Local voice transcription with Whisper (faster-whisper). No API, no network after setup."""

import asyncio
import logging
import tempfile
import time
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_WHISPER_MODEL = "medium"  # "small" is faster, "large-v3" more accurate
LANGUAGE = "fr"


class TranscriptionError(Exception):
    """The voice message could not be transcribed."""


class LocalTranscriber:
    """Transcribes voice messages on this computer.

    The model is downloaded once (Hugging Face cache) and loaded on first use.
    """

    def __init__(self, model_size: str = DEFAULT_WHISPER_MODEL, model: Any = None) -> None:
        self._model_size = model_size
        self._model = model  # injectable for tests
        self._lock = asyncio.Lock()

    async def preload(self) -> None:
        """Load (and download the first time) the model in the background. Never raises."""
        async with self._lock:
            try:
                await asyncio.to_thread(self._load_model)
            except Exception:
                logger.exception("Could not load the Whisper model (will retry on next voice)")

    async def transcribe(self, audio: bytes, suffix: str = ".ogg") -> str:
        """Return the text of a voice message ("" if nothing was said).

        Raises TranscriptionError.
        """
        async with self._lock:  # one transcription at a time: Whisper uses all CPU cores
            try:
                return await asyncio.to_thread(self._transcribe_sync, audio, suffix)
            except TranscriptionError:
                raise
            except Exception as exc:  # model download, corrupt audio, out of memory...
                raise TranscriptionError(f"{type(exc).__name__}: {exc}") from exc

    def _load_model(self) -> Any:
        if self._model is None:
            from faster_whisper import WhisperModel  # heavy import, only when needed

            logger.info(
                "Loading Whisper model '%s' (downloaded the first time, may take a few minutes)",
                self._model_size,
            )
            start = time.monotonic()
            self._model = WhisperModel(self._model_size, device="cpu", compute_type="int8")
            logger.info("Whisper model loaded in %.1fs", time.monotonic() - start)
        return self._model

    def _transcribe_sync(self, audio: bytes, suffix: str) -> str:
        model = self._load_model()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / f"voice{suffix}"
            path.write_bytes(audio)
            start = time.monotonic()
            segments, info = model.transcribe(str(path), language=LANGUAGE, vad_filter=True)
            text = " ".join(segment.text.strip() for segment in segments).strip()
        logger.info(
            "Transcribed %.1fs of audio in %.1fs (%d characters)",
            getattr(info, "duration", 0.0), time.monotonic() - start, len(text),
        )
        return text
