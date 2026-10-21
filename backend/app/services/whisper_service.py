"""OpenAI transcription for authoritative IELTS answer transcripts."""

import math
import mimetypes
from pathlib import Path
from typing import Any

from openai import AsyncOpenAI

from app.core.config import settings
from app.models.audio import TranscriptionResponse


class WhisperService:
    """Transcribe speech with gpt-transcribe or the legacy Whisper model."""

    def __init__(self, client: AsyncOpenAI | None = None):
        self.api_key = settings.OPENAI_API_KEY
        self.model = settings.OPENAI_TRANSCRIPTION_MODEL
        self.timeout = settings.OPENAI_TRANSCRIPTION_TIMEOUT_SECONDS
        self._client = client

    async def transcribe(
        self,
        audio_data: bytes,
        audio_filename: str = "recording.wav",
        language: str = "en",
        context: str | None = None,
    ) -> TranscriptionResponse:
        if not self.api_key and self._client is None:
            raise RuntimeError("OPENAI_API_KEY is not configured for transcription")
        if not audio_data:
            raise ValueError("Audio data is empty")

        filename = Path(audio_filename or "recording.wav").name
        content_type = mimetypes.guess_type(filename)[0] or "application/octet-stream"
        prompt = (
            "English IELTS speaking practice. Transcribe verbatim. Preserve the learner's "
            "fillers, repetitions, false starts, and grammatical errors; do not rewrite."
        )
        if context:
            prompt += f" The speaking question is: {context.strip()[:600]}"

        owns_client = self._client is None
        client = self._client or AsyncOpenAI(api_key=self.api_key, timeout=self.timeout)
        try:
            request = dict(
                model=self.model,
                file=(filename, audio_data, content_type),
                prompt=prompt,
            )
            if self.model == "whisper-1":
                # Timestamp granularities are only supported by whisper-1.
                request.update(
                    language=language,
                    response_format="verbose_json",
                    timestamp_granularities=["segment", "word"],
                    temperature=0.0,
                )
            else:
                # gpt-transcribe replaces the singular language hint with an
                # array supplied in the request body.
                request["extra_body"] = {"languages": [language]}
            response = await client.audio.transcriptions.create(**request)
        finally:
            if owns_client:
                await client.close()

        payload = response.model_dump() if hasattr(response, "model_dump") else dict(response)
        segments = [self._segment_dict(item) for item in payload.get("segments") or []]
        words = self._word_dicts(payload.get("words") or [], segments)
        duration = float(payload.get("duration") or self._duration_from_evidence(words, segments))

        log_probs = [
            float(item["avg_logprob"])
            for item in segments
            if item.get("avg_logprob") is not None
        ]
        confidence = math.exp(min(0.0, sum(log_probs) / len(log_probs))) if log_probs else 0.0

        return TranscriptionResponse(
            transcript=(payload.get("text") or "").strip(),
            confidence=round(max(0.0, min(1.0, confidence)), 4),
            duration=duration,
            words=words,
            segments=segments,
            provider="openai",
            model=self.model,
            raw_response=payload,
        )

    @staticmethod
    def _segment_dict(item: Any) -> dict:
        segment = item.model_dump() if hasattr(item, "model_dump") else dict(item)
        return {
            "start": float(segment.get("start") or 0.0),
            "end": float(segment.get("end") or 0.0),
            "avg_logprob": segment.get("avg_logprob"),
            "no_speech_prob": segment.get("no_speech_prob"),
            "compression_ratio": segment.get("compression_ratio"),
        }

    @classmethod
    def _word_dicts(cls, raw_words: list[Any], segments: list[dict]) -> list[dict]:
        words = []
        for item in raw_words:
            word = item.model_dump() if hasattr(item, "model_dump") else dict(item)
            start = float(word.get("start") or 0.0)
            end = float(word.get("end") or start)
            probability = cls._segment_probability(start, end, segments)
            words.append({
                "word": str(word.get("word") or "").strip(),
                "start": start,
                "end": end,
                # whisper-1 does not expose calibrated word confidence. Segment
                # log probability is retained as an explicitly uncalibrated proxy.
                "probability": probability,
            })
        return [word for word in words if word["word"]]

    @staticmethod
    def _segment_probability(start: float, end: float, segments: list[dict]) -> float | None:
        midpoint = (start + end) / 2
        for segment in segments:
            if segment["start"] <= midpoint <= segment["end"]:
                value = segment.get("avg_logprob")
                return round(math.exp(min(0.0, float(value))), 4) if value is not None else None
        return None

    @staticmethod
    def _duration_from_evidence(words: list[dict], segments: list[dict]) -> float:
        ends = [float(item.get("end") or 0.0) for item in [*words, *segments]]
        return max(ends, default=0.0)
