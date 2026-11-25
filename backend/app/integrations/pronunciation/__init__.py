"""Acoustic evidence for the pronunciation band, derived from transcription output.

Accuracy comes from ASR confidence, and Fluency and Prosody come from word timing.
These are proxies, not phoneme-level pronunciation assessment. When the transcription
returns no timing or confidence evidence, every value is None: the band is unavailable,
not guessed.
"""

from types import SimpleNamespace
from typing import Protocol

from app.integrations.stt.contracts import TranscriptionResponse


class PronunciationEvaluator(Protocol):
    def assess(self, transcription: TranscriptionResponse, fallback_duration: float,
               audio: bytes | None = None, reference_text: str | None = None): ...


class DiagnosticEvaluator:
    @staticmethod
    def assess(transcription, fallback_duration: float,
               audio: bytes | None = None, reference_text: str | None = None):
        words = transcription.words or []
        duration = transcription.duration or fallback_duration
        evidence_available = bool(words and transcription.confidence > 0)

        pauses = []
        for previous, current in zip(words, words[1:]):
            gap = max(0.0, float(current.get("start", 0)) - float(previous.get("end", 0)))
            if gap >= 0.3:
                pauses.append(gap)

        pause_ratio = min(1.0, sum(pauses) / duration) if duration > 0 else 1.0
        long_pauses = sum(gap >= 1.0 for gap in pauses)
        words_per_minute = len(words) / duration * 60 if duration > 0 else 0.0

        if evidence_available:
            accuracy = round(transcription.confidence * 100, 2)
            timing = round(max(0.0, 100.0 - pause_ratio * 100.0 - long_pauses * 4.0), 2)
        else:
            accuracy = None
            timing = None

        pronunciation = 0.6 * accuracy + 0.4 * timing if evidence_available else None

        word_details = [SimpleNamespace(
            word=word["word"],
            # Word confidence is only known when the provider returned per-word probabilities.
            accuracy_score=(
                round(float(word["probability"]) * 100, 2)
                if word.get("probability") is not None else None
            ),
            error_type=None,
            phonemes=[],
        ) for word in (words or [{"word": word} for word in transcription.transcript.split()])]

        raw = {
            "provider": transcription.provider,
            "model": transcription.model,
            "diagnostic_only": True,
            "calibrated": False,
            "evidence_available": evidence_available,
            "formula": "pronunciation = 0.6 × accuracy + 0.2 × fluency + 0.2 × prosody",
            "limitations": (
                "ASR confidence and word timing are proxies, not phoneme-level pronunciation assessment."
            ),
            "asr_confidence": transcription.confidence,
            "words_per_minute": round(words_per_minute, 1) if words else None,
            "pause_ratio": round(pause_ratio, 3),
            "long_pauses": long_pauses,
            "segments": transcription.segments,
        }
        return SimpleNamespace(
            accuracy_score=accuracy,
            fluency_score=timing,
            prosody_score=timing,
            pronunciation_score=round(pronunciation, 2) if pronunciation is not None else None,
            completeness_score=None,
            words=word_details,
            raw_response=raw,
        )


# Historical Python import name retained for callers of the diagnostic adapter.
AcousticService = DiagnosticEvaluator


def create_evaluator():
    from logging import getLogger
    from pathlib import Path

    from app.infra.config import settings

    if settings.PRONUNCIATION_EVALUATOR == "diagnostic":
        return DiagnosticEvaluator()
    directory = (Path(__file__).resolve().parents[3] / settings.PHONEME_MODEL_DIR).resolve()
    if not all((directory / file).is_file() for file in ("model.onnx", "vocab.json")):
        getLogger(__name__).warning("Phoneme ONNX model or vocabulary missing in %s; using diagnostic evaluator", directory)
        return DiagnosticEvaluator()

    from .evaluator import GopEvaluator

    return GopEvaluator(directory)
