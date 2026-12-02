"""Tests for the local (faster-whisper) transcription provider.

Unit tests use a fake model and run everything. The integration test runs the real model
on tests/fixtures/ielts_sample_en.wav and is opt-in, because the weights are large:

    RUN_LOCAL_WHISPER=1 python -m unittest tests.test_local_whisper
"""

import io
import math
import os
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from fastapi import HTTPException

from app.infra.config import settings
from app.domain.assessment import AssessmentService
from app.integrations.audio import AudioPreprocessor
from app.integrations.stt.local import LocalWhisperService
from app.integrations.stt import create_transcriber
from app.integrations.stt.openai import WhisperService

FIXTURE = Path(__file__).parent / "fixtures" / "ielts_sample_en.wav"
QUESTION_ID = "3f1c1f2e-0000-4000-8000-000000000001"


class FakeWhisperModel:
    """Mimics faster-whisper's transcribe(): returns (segment iterator, info)."""

    def __init__(self, segments, duration):
        self._segments = segments
        self._duration = duration
        self.calls = []

    def transcribe(self, audio, **kwargs):
        self.calls.append((audio, kwargs))
        info = SimpleNamespace(duration=self._duration, language="en", language_probability=1.0)
        return iter(self._segments), info


def _fake_segments():
    words = [
        SimpleNamespace(word=" I", start=0.0, end=0.5, probability=0.95),
        SimpleNamespace(word=" live", start=0.5, end=1.0, probability=0.90),
        SimpleNamespace(word=" in", start=1.0, end=1.4, probability=0.99),
        SimpleNamespace(word=" Quang", start=1.4, end=1.9, probability=0.42),
    ]
    return [SimpleNamespace(
        text=" I live in Quang.", start=0.0, end=2.0,
        avg_logprob=math.log(0.8), no_speech_prob=0.01, compression_ratio=1.1,
        words=words,
    )]


class LocalWhisperUnitTests(unittest.IsolatedAsyncioTestCase):
    async def test_maps_model_output_to_transcription_response(self):
        model = FakeWhisperModel(_fake_segments(), duration=2.0)
        service = LocalWhisperService(model=model)

        result = await service.transcribe(b"wav-bytes", context="Describe a park.")

        self.assertEqual(result.transcript, "I live in Quang.")
        self.assertEqual(result.provider, "faster-whisper")
        self.assertEqual(result.model, settings.LOCAL_WHISPER_MODEL)
        self.assertEqual(result.duration, 2.0)
        self.assertAlmostEqual(result.confidence, 0.8, places=3)  # exp(mean avg_logprob)
        self.assertEqual(len(result.segments), 1)
        self.assertAlmostEqual(result.segments[0]["avg_logprob"], math.log(0.8))

    async def test_keeps_the_models_own_word_probabilities(self):
        # The segment logprob gives 0.8 for every word. The model's own per-word values must win.
        model = FakeWhisperModel(_fake_segments(), duration=2.0)
        result = await LocalWhisperService(model=model).transcribe(b"wav-bytes")

        probabilities = [w["probability"] for w in result.words]
        self.assertEqual(probabilities, [0.95, 0.90, 0.99, 0.42])
        self.assertEqual([w["word"] for w in result.words], ["I", "live", "in", "Quang"])

    async def test_requests_word_timestamps_and_the_ielts_prompt(self):
        model = FakeWhisperModel(_fake_segments(), duration=2.0)
        await LocalWhisperService(model=model).transcribe(b"wav-bytes", context="Describe a park.")

        audio, kwargs = model.calls[0]
        self.assertIsInstance(audio, io.BytesIO)
        self.assertEqual(audio.getvalue(), b"wav-bytes")
        self.assertTrue(kwargs["word_timestamps"])
        self.assertTrue(kwargs["vad_filter"])  # silence must not become a hallucinated transcript
        self.assertEqual(kwargs["language"], "en")
        self.assertIn("IELTS speaking practice", kwargs["initial_prompt"])
        self.assertIn("Describe a park.", kwargs["initial_prompt"])

    async def test_short_recording_uses_one_bounded_decode(self):
        model = FakeWhisperModel(_fake_segments(), duration=4.0)
        await LocalWhisperService(model=model).transcribe(_silent_wav(seconds=4), context="An unrelated topic")
        _, options = model.calls[0]
        self.assertEqual(options["temperature"], 0.0)
        self.assertEqual(options["max_new_tokens"], 48)
        self.assertTrue(options["word_timestamps"])

    async def test_rejects_empty_audio_before_the_model_runs(self):
        model = FakeWhisperModel([], duration=0.0)
        with self.assertRaises(ValueError):
            await LocalWhisperService(model=model).transcribe(b"")
        self.assertEqual(model.calls, [])


class ProviderSelectionTests(unittest.TestCase):
    def test_openai_is_the_default_provider(self):
        self.assertEqual(type(settings).model_fields["TRANSCRIPTION_PROVIDER"].default, "openai")
        with mock.patch.object(settings, "TRANSCRIPTION_PROVIDER", "openai"):
            self.assertIsInstance(create_transcriber(), WhisperService)

    def test_local_provider_can_be_selected(self):
        with mock.patch.object(settings, "TRANSCRIPTION_PROVIDER", "local"):
            self.assertIsInstance(create_transcriber(), LocalWhisperService)

    def test_unknown_provider_fails_loudly(self):
        with mock.patch.object(settings, "TRANSCRIPTION_PROVIDER", "azure"):
            with self.assertRaises(ValueError):
                create_transcriber()

    def test_assessment_pipeline_uses_the_selected_provider(self):
        with mock.patch.object(settings, "TRANSCRIPTION_PROVIDER", "local"):
            self.assertIsInstance(AssessmentService().whisper_service, LocalWhisperService)


def _silent_wav(seconds: float = 2.0, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x00\x00" * int(seconds * rate))
    return buffer.getvalue()


@unittest.skipUnless(
    os.environ.get("RUN_LOCAL_WHISPER") == "1",
    "set RUN_LOCAL_WHISPER=1 to run the real local Whisper model (weights download on first run)",
)
class RealLocalWhisperTests(unittest.IsolatedAsyncioTestCase):
    """Runs the real model and the real audio preprocessing. Only the LLM and gatekeeper are stubbed."""

    async def _assess(self, audio_bytes: bytes):
        service = AssessmentService(transcriber=LocalWhisperService())
        llm = {"FC": {"score": 6.0}, "LR": {"score": 6.0}, "GRA": {"score": 6.0}, "thought_process": "ok"}
        with mock.patch.object(service.gatekeeper_service, "check_relevance", mock.AsyncMock(return_value=(True, 90))), \
                mock.patch.object(service.llm_service, "analyze_comprehensive_stage2", mock.AsyncMock(return_value=llm)):
            return await service.run_assessment_pipeline(
                audio_data=audio_bytes, audio_filename="clip.wav", question_text="Describe a park.",
                user_id="user-1", question_id=QUESTION_ID,
            )

    async def test_real_answer_returns_diagnostics_from_real_timing(self):
        result = await self._assess(FIXTURE.read_bytes())

        transcript = result.student_transcript.lower()
        self.assertTrue("quang" in transcript or "beach" in transcript, transcript)
        self.assertIsNone(result.band_scores.pronunciation)
        self.assertIsNotNone(result.speech_evidence["pronunciation_score"])
        self.assertTrue(1.0 <= result.overall_band <= 9.0)
        self.assertTrue(result.azure_pronunciation["raw_data"]["evidence_available"])
        self.assertTrue(result.color_coded_transcript)
        self.assertTrue(all(token.color in {"green", "amber", "red"} for token in result.color_coded_transcript))

    async def test_silence_is_not_assessed_as_speech(self):
        audio_bytes = _silent_wav()
        try:
            result = await self._assess(audio_bytes)
        except HTTPException as error:
            self.assertEqual(error.status_code, 400)
            self.assertIn("speech", error.detail.lower())
        else:
            # Whisper may return an empty transcript or a short hallucination for silence.
            # Either way the answer must not get a pronunciation band built on nothing.
            self.assertLessEqual(len(result.student_transcript.strip()), 40)

    async def test_real_audio_preprocessing_gives_a_positive_duration(self):
        duration = await AudioPreprocessor.get_audio_duration(FIXTURE.read_bytes())
        self.assertGreater(duration, 1.0)


if __name__ == "__main__":
    unittest.main()
