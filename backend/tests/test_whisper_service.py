import math
import types
import unittest

from app.integrations.stt.contracts import TranscriptionResponse
from app.integrations.pronunciation import AcousticService
from app.integrations.stt.openai import WhisperService


class _FakeTranscriptions:
    def __init__(self, payload):
        self.payload = payload
        self.kwargs = None

    async def create(self, **kwargs):
        self.kwargs = kwargs
        return types.SimpleNamespace(model_dump=lambda: self.payload)


class _FakeClient:
    def __init__(self, payload):
        self.audio = types.SimpleNamespace(transcriptions=_FakeTranscriptions(payload))


class WhisperServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_transcribes_with_deterministic_ielts_profile_and_evidence(self):
        payload = {
            "text": "Um I live in Quang Tri.",
            "duration": 2.0,
            "segments": [{
                "start": 0.0,
                "end": 2.0,
                "avg_logprob": -0.1,
                "no_speech_prob": 0.01,
                "compression_ratio": 1.1,
            }],
            "words": [
                {"word": "Um", "start": 0.0, "end": 0.2},
                {"word": "I", "start": 0.3, "end": 0.4},
                {"word": "live", "start": 0.5, "end": 0.8},
                {"word": "in", "start": 0.9, "end": 1.0},
                {"word": "Quang Tri", "start": 1.1, "end": 1.8},
            ],
        }
        client = _FakeClient(payload)
        service = WhisperService(client=client)
        service.model = "whisper-1"

        result = await service.transcribe(
            b"wav-data",
            audio_filename="../unsafe.wav",
            context="Where is your hometown?",
        )

        self.assertEqual(result.transcript, payload["text"])
        self.assertEqual(result.provider, "openai")
        self.assertAlmostEqual(result.confidence, math.exp(-0.1), places=4)
        self.assertEqual(result.words[-1]["word"], "Quang Tri")
        call = client.audio.transcriptions.kwargs
        self.assertEqual(call["model"], service.model)
        self.assertEqual(call["language"], "en")
        self.assertEqual(call["temperature"], 0.0)
        self.assertEqual(call["response_format"], "verbose_json")
        self.assertEqual(call["file"][0], "unsafe.wav")
        self.assertIn("Preserve", call["prompt"])
        self.assertIn("Where is your hometown?", call["prompt"])

    async def test_recommended_model_uses_plural_language_hint_without_timestamps(self):
        client = _FakeClient({"text": "I live in Quang Tri."})
        service = WhisperService(client=client)
        service.model = "gpt-transcribe"

        result = await service.transcribe(b"wav-data", context="Where do you live?")

        call = client.audio.transcriptions.kwargs
        self.assertEqual(result.transcript, "I live in Quang Tri.")
        self.assertEqual(call["extra_body"], {"languages": ["en"]})
        self.assertNotIn("language", call)
        self.assertNotIn("timestamp_granularities", call)
        self.assertEqual(result.words, [])

    async def test_rejects_empty_audio_before_api_call(self):
        service = WhisperService(client=_FakeClient({}))
        with self.assertRaisesRegex(ValueError, "empty"):
            await service.transcribe(b"")


class AcousticServiceTests(unittest.TestCase):
    def test_marks_legacy_metrics_as_uncalibrated_diagnostics(self):
        transcription = TranscriptionResponse(
            transcript="I live here",
            confidence=0.8,
            duration=2.0,
            words=[
                {"word": "I", "start": 0.0, "end": 0.2, "probability": 0.9},
                {"word": "live", "start": 0.3, "end": 0.7, "probability": 0.8},
                {"word": "here", "start": 1.2, "end": 1.6, "probability": 0.7},
            ],
            segments=[],
            provider="openai",
            model="whisper-1",
            raw_response={},
        )

        result = AcousticService.assess(transcription, fallback_duration=2.0)

        self.assertTrue(result.raw_response["diagnostic_only"])
        self.assertFalse(result.raw_response["calibrated"])
        self.assertEqual(result.raw_response["words_per_minute"], 90.0)
        self.assertEqual(result.accuracy_score, 80.0)
        self.assertEqual([word.word for word in result.words], ["I", "live", "here"])


if __name__ == "__main__":
    unittest.main()
