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
