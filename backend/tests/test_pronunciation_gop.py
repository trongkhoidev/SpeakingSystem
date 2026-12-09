import unittest

import numpy as np

from app.integrations.pronunciation.fluency import DEFAULTS, measure
from app.integrations.pronunciation.prosody import measure as prosody, npvi, tracks


class SpeechFeaturesTest(unittest.TestCase):
    def test_fluency(self):
        words = [(0, "Um", 0, .25), (1, "um", .25, .5), (2, "hi", 1.5, 1.75)]
        _, features = measure(words, DEFAULTS)
        self.assertAlmostEqual(features["articulation_rate"], 4)
        self.assertEqual(features["mean_length_of_run"], 1.5)
        self.assertEqual(features["long_pauses"], 1)
        self.assertEqual(features["filler_rate"], 100)

    def test_breaks_and_rhythm(self):
        words = [(0, "hi", 0, .2), (1, "there.", .6, .8), (2, "yes", .81, 1)]
        _, _, errors, _ = prosody(words, (np.array([]), np.array([])), DEFAULTS)
        self.assertEqual(errors, {1: "UnexpectedBreak", 2: "MissingBreak"})
        self.assertEqual(npvi([[.2, .2, .2]]), 0)

    def test_monotone(self):
        t = np.arange(32000) / 16000
        for sweep, expected in [(0, ["Monotone"]), (50, [])]:
            pitch, _ = tracks(np.sin(2 * np.pi * (120 * t + sweep * t**2 / 2)), DEFAULTS)
            self.assertEqual(prosody([], pitch, DEFAULTS)[3], expected)


class CtcTest(unittest.TestCase):
    def test_forward_and_alignment(self):
        from itertools import groupby, product

        from app.integrations.pronunciation.ctc import ctc_align, ctc_forward

        p = np.array([[.1, .8, .1], [.8, .1, .1], [.1, .1, .8], [.8, .1, .1]])
        expected = sum(np.prod(p[np.arange(4), path]) for path in product(range(3), repeat=4)
                       if [item for item, _ in groupby(path) if item] == [1, 2])
        self.assertAlmostEqual(np.exp(ctc_forward(np.log(p), [1, 2], 0)), expected)
        self.assertEqual(ctc_align(np.log(p), [1, 2], 0), [(0, 1), (1, 3)])

    def test_gop_substitution(self):
        from app.integrations.pronunciation.gop import score_word

        vocab = dict(TH=1, T=2, IH=3, NG=4, K=5)
        for observed, error in [(2, "Mispronunciation"), (1, None)]:
            p = np.full((4, 6), .001)
            p[np.arange(4), [observed, 3, 4, 5]] = .995
            details, raw = score_word(np.log(p), ["TH", "IH", "NG", "K"], vocab, 0, DEFAULTS)
            self.assertEqual(details[0].errortype, error)
            self.assertEqual(raw[0]["heard"], "T" if error else None)
            if not error:
                self.assertGreater(details[0].accuracy_score, 95)

    def test_vocabulary(self):
        import cmudict

        from app.integrations.pronunciation.acoustic import IPA, phone_mapping

        vocabulary = {phone: index for index, phone in enumerate(["<pad>", *IPA.values()])}
        phones, blank = phone_mapping(vocabulary)
        with cmudict.phones_stream() as stream:
            self.assertEqual(set(phones), {line.decode().split()[0] for line in stream})
        self.assertEqual(len(set(phones.values())), 39)
        self.assertNotIn(blank, phones.values())


class LocalModelTest(unittest.TestCase):
    def test_fixture(self):
        import json
        from pathlib import Path

        from app.integrations.pronunciation import DiagnosticEvaluator, create_evaluator
        from app.integrations.pronunciation.evaluator import GopEvaluator
        from app.integrations.pronunciation.lexicon import pronounce
        from app.integrations.stt.contracts import TranscriptionResponse

        evaluator = create_evaluator()
        if not isinstance(evaluator, GopEvaluator):
            self.skipTest("Local ONNX phoneme model unavailable")
        fixtures = Path(__file__).parent / "fixtures"
        for line in (fixtures / "manifest.jsonl").read_text().splitlines():
            row = json.loads(line)
            transcript = TranscriptionResponse(transcript=row["hypothesis"], duration=0,
                                                words=[], confidence=.9, provider="fixture",
                                                model="fixture", raw_response={})
            result = evaluator.assess(transcript, 0, (fixtures / row["audio"]).read_bytes())
            if not transcript.transcript:
                self.assertIsNone(result.pronunciation_score)
                continue
            for word in result.words:
                if pronounce(word.word):
                    self.assertGreater(len(word.phonemes), 0)
                    self.assertTrue(0 <= word.accuracy_score <= 100)
                else:
                    self.assertIsNone(word.accuracy_score)
            spans = result.raw_response["alignment"]
            self.assertTrue(all(a["end"] <= b["start"] for a, b in zip(spans, spans[1:])))
            self.assertIsNotNone(result.fluency_score)
            self.assertIsNotNone(result.prosody_score)
            self.assertNotEqual(result.prosody_score, DiagnosticEvaluator.assess(transcript, 0).prosody_score)
            self.assertLessEqual(
                {"phoneme_model", "alignment", "gop", "stress_errors", "fluency_features",
                 "prosody_features", "flags", "timings_ms", "calibrated"},
                result.raw_response.keys(),
            )

    def test_missing_model_falls_back(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from app.infra.config import settings
        from app.integrations.pronunciation import DiagnosticEvaluator, create_evaluator

        with TemporaryDirectory() as directory, patch.object(settings, "PHONEME_MODEL_DIR", directory), \
                patch.object(settings, "PRONUNCIATION_EVALUATOR", "auto"):
            with self.assertLogs("app.integrations.pronunciation", "WARNING"):
                self.assertIsInstance(create_evaluator(), DiagnosticEvaluator)

    def test_gate_requires_all_held_out_thresholds(self):
        import io
        import wave
        from pathlib import Path
        from types import SimpleNamespace
        from unittest.mock import patch

        from app.integrations.pronunciation.evaluator import GopEvaluator
        from app.integrations.stt.contracts import TranscriptionResponse

        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
            wav.writeframes(b"\x00\x00" * 1600)
        transcription = TranscriptionResponse(transcript="zzyzz", confidence=.9, duration=.1,
                                              words=[], provider="fixture", model="fixture", raw_response={})
        model = SimpleNamespace(name="fixture", phones={}, blank=0, infer=lambda samples: np.empty((0, 0)))
        config = dict(DEFAULTS, calibrated=True, phoneme_model=model.name, pcc=dict(DEFAULTS["pcc_gate"]))
        evaluator = GopEvaluator(Path("mock"), config)
        with patch("app.integrations.pronunciation.evaluator.load_model", return_value=model):
            self.assertFalse(evaluator.assess(transcription, .1, audio.getvalue()).raw_response["diagnostic_only"])
            config["pcc"]["phone"] -= .01
            self.assertTrue(evaluator.assess(transcription, .1, audio.getvalue()).raw_response["diagnostic_only"])

    def test_reference_completeness(self):
        from app.integrations.pronunciation.evaluator import GopEvaluator
        from app.integrations.stt.contracts import TranscriptionResponse

        transcription = TranscriptionResponse(transcript="I read", confidence=.9, duration=.1,
                                              words=[], provider="fixture", model="fixture", raw_response={})
        result = GopEvaluator().assess(transcription, .1, reference_text="I can read.")
        self.assertAlmostEqual(result.completeness_score, 200 / 3)
        self.assertEqual([word.word for word in result.words], ["I", "can", "read"])
        self.assertEqual(result.words[1].error_type, "Omission")
        self.assertEqual(result.words[1].accuracy_score, 0)
