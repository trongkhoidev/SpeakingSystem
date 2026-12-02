"""Local speech-to-text with faster-whisper, running the whisper-1 weights (large-v2) on this machine.

No per-minute fee. Word timestamps and per-word probabilities come from the model itself,
so the pronunciation formula gets real timing and confidence evidence.
"""

import asyncio
import io
import logging
import math
import wave
import threading
from typing import Any

from app.infra.config import settings
from app.integrations.stt.contracts import TranscriptionResponse
from app.integrations.stt.openai import build_prompt, build_transcription_response

logger = logging.getLogger(__name__)

PROVIDER_NAME = "faster-whisper"

_model_lock = threading.Lock()
_loaded_model: Any = None


def _load_model() -> Any:
    """Load the cached model once per process."""
    global _loaded_model
    with _model_lock:
        if _loaded_model is None:
            from faster_whisper import WhisperModel

            device = settings.LOCAL_WHISPER_DEVICE
            compute_type = settings.LOCAL_WHISPER_COMPUTE_TYPE
            logger.info(f"Loading local Whisper model {settings.LOCAL_WHISPER_MODEL} ({device}, {compute_type})")
            try:
                _loaded_model = WhisperModel(settings.LOCAL_WHISPER_MODEL, device=device, compute_type=compute_type, local_files_only=True)
            except Exception as error:
                # MPS is only present on Apple Silicon. Elsewhere (e.g. a Linux container) use CPU int8.
                if device == "cpu":
                    raise
                logger.warning(f"Whisper device {device} unavailable ({error}); falling back to CPU int8")
                _loaded_model = WhisperModel(settings.LOCAL_WHISPER_MODEL, device="cpu", compute_type="int8", local_files_only=True)
        return _loaded_model


def preload_model() -> None:
    """Load the model at startup so the first learner does not wait for the download."""
    _load_model()


class LocalWhisperService:
    """Same interface as WhisperService, so the assessment pipeline can use either."""

    def __init__(self, model: Any = None):
        self.model_name = settings.LOCAL_WHISPER_MODEL
        self._model = model  # injected in tests; production uses the shared loaded model
        # One transcription at a time: concurrent calls would compete for the same CPU
        # and multiply memory use. This is a lock around the synchronous call below.
        self._run_lock = threading.Lock()

    configured = True
    provider = PROVIDER_NAME

    async def transcribe(
        self,
        audio_data: bytes,
        audio_filename: str = "recording.wav",
        language: str = "en",
        context: str | None = None,
    ) -> TranscriptionResponse:
        if not audio_data:
            raise ValueError("Audio data is empty")
        prompt = build_prompt(context)
        # The model call is CPU-bound and can take seconds: keep it off the event loop.
        return await asyncio.to_thread(self._transcribe_sync, audio_data, language, prompt)

    def _transcribe_sync(self, audio_data: bytes, language: str, prompt: str) -> TranscriptionResponse:
        model = self._model or _load_model()
        source = io.BytesIO(audio_data)
        max_new_tokens = None
        try:
            with wave.open(source, "rb") as wav:
                duration = wav.getnframes() / wav.getframerate()
            # A short clip cannot justify decoding a full 30-second token window.
            if duration < 30:
                max_new_tokens = max(32, math.ceil(duration * 12))
        except (EOFError, wave.Error):
            pass
        source.seek(0)
        with self._run_lock:
            segments_iter, info = model.transcribe(
                source,
                language=language,
                initial_prompt=prompt,
                word_timestamps=True,
                # Silero VAD: without it, silence comes back as a hallucinated "Thank you."
                vad_filter=True,
                beam_size=5,
                temperature=0.0,
                max_new_tokens=max_new_tokens,
            )
            segments = list(segments_iter)

        payload = {
            "text": " ".join(segment.text.strip() for segment in segments).strip(),
            "duration": float(info.duration),
            "segments": [
                {
                    "start": segment.start,
                    "end": segment.end,
                    "avg_logprob": segment.avg_logprob,
                    "no_speech_prob": segment.no_speech_prob,
                    "compression_ratio": segment.compression_ratio,
                }
                for segment in segments
            ],
            "words": [
                {
                    "word": word.word,
                    "start": word.start,
                    "end": word.end,
                    "probability": word.probability,
                }
                for segment in segments
                for word in (segment.words or [])
            ],
        }
        return build_transcription_response(payload, model=self.model_name, provider=PROVIDER_NAME)
