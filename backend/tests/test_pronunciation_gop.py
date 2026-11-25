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
        self.assertEqual(set(phones), {phone for phone, _ in cmudict.phones()})
        self.assertEqual(len(set(phones.values())), 39)
        self.assertNotIn(blank, phones.values())


class LocalModelTest(unittest.TestCase):
    def test_fixture(self):
        import json
        from pathlib import Path

        from app.integrations.pronunciation import create_evaluator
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
