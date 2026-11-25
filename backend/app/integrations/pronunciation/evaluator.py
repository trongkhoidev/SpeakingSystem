import numpy as np

from . import DiagnosticEvaluator
from .fluency import DEFAULTS, measure, timed_words, weighted
from .prosody import measure as measure_prosody, tracks, waveform


class GopEvaluator:
    def __init__(self, config=None):
        self.config = DEFAULTS if config is None else config

    def assess(self, transcription, fallback_duration, audio=None, reference_text=None):
        result = DiagnosticEvaluator.assess(transcription, fallback_duration)
        words = list(timed_words(transcription.words or []))
        pitch, _ = tracks(waveform(audio) if audio else np.array([]), self.config)
        result.fluency_score, fluency = measure(words, self.config)
        result.prosody_score, prosody, errors, flags = measure_prosody(words, pitch, self.config)
        for index, error in errors.items():
            result.words[index].error_type = error
        scores = dict(accuracy=result.accuracy_score, fluency=result.fluency_score, prosody=result.prosody_score)
        weights = self.config["pronunciation_weights"]
        result.pronunciation_score = weighted(scores, weights) if all(x is not None for x in scores.values()) else None
        result.raw_response.update(fluency_features=fluency, prosody_features=prosody, flags=flags)
        return result
