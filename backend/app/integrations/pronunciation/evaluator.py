import logging
import wave
from difflib import SequenceMatcher
from time import perf_counter
from types import SimpleNamespace

import numpy as np

from . import DiagnosticEvaluator
from .acoustic import FRAME_SECONDS, load_model
from .ctc import ctc_align
from .fluency import DEFAULTS, measure, timed_words, weighted
from .gop import score_word
from .lexicon import normalize, pronounce
from .prosody import SAMPLE_RATE
from .prosody import measure as measure_prosody, stress_features, tracks, waveform

logger = logging.getLogger(__name__)


def match_reference(words, reference):
    matcher = SequenceMatcher(None, [normalize(word) for word in reference],
                              [normalize(word.word) for word in words], autojunk=False)
    matches = {}
    for tag, i, j, a, b in matcher.get_opcodes():
        if tag == "equal":
            matches.update(zip(range(i, j), range(a, b)))
    return matches


class GopEvaluator:
    def __init__(self, directory=None, config=None):
        self.directory = directory
        self.config = DEFAULTS if config is None else config

    def assess(self, transcription, fallback_duration, audio=None, reference_text=None):
        started = perf_counter()
        result = DiagnosticEvaluator.assess(transcription, fallback_duration)
        words = list(timed_words(transcription.words or []))
        try:
            samples = waveform(audio) if audio else np.array([])
        except (EOFError, wave.Error, ValueError):
            logger.warning("Invalid pronunciation WAV; using diagnostic evidence")
            return result
        pitch, intensity = tracks(samples, self.config)
        reference = [word for word in (reference_text or "").split() if normalize(word)]
        matches = match_reference(result.words, reference) if reference else {}
        if reference:
            result.completeness_score = 100 * len(matches) / len(reference)
        canonical = ({observed: reference[expected] for expected, observed in matches.items()}
                     if reference else {i: word.word for i, word in enumerate(result.words)})
        model = load_model(self.directory) if self.directory and canonical and samples.size else None
        alignment, gop, vowels, stress_errors, word_stress = [], [], {}, [], {}
        stress = reduction = None
        timings = {}
        if self.directory:
            for word in result.words:
                word.accuracy_score = None
            result.accuracy_score = None
        if model:
            step = perf_counter()
            logp = model.infer(samples) if canonical else np.empty((0, 0))
            timings["inference"] = (perf_counter() - step) * 1000
            step = perf_counter()
            pronunciations = [(i, phones) for i, word in canonical.items() if (phones := pronounce(word))]
            labels = [model.phones[p.rstrip("012")] for _, phones in pronunciations for p in phones]
            spans = ctc_align(logp, labels, model.blank)
            timings["alignment"] = (perf_counter() - step) * 1000
            step = perf_counter()
            offset = 0
            aligned_vowels = []
            restrict = len(samples) / SAMPLE_RATE > self.config["confusion_after_seconds"]
            for index, phones in pronunciations if spans else []:
                word = result.words[index]
                local = spans[offset:offset + len(phones)]
                offset += len(phones)
                start, end = local[0][0], local[-1][1]
                padding = self.config["window_padding"]
                word.phonemes, raw = score_word(logp[max(0, start - padding):end + padding],
                                                [p.rstrip("012") for p in phones],
                                                model.phones, model.blank, self.config, restrict=restrict)
                for detail, phone in zip(word.phonemes, phones):
                    detail.phoneme = phone  # keep CMUdict stress digit so the UI can mark stress
                alignment.append(dict(index=index, word=word.word, start=start * FRAME_SECONDS,
                                      end=end * FRAME_SECONDS))
                gop.append(dict(index=index, word=word.word, phonemes=raw))
                if raw:
                    word.accuracy_score = sum(p["score"] for p in raw) / len(raw)
                    if word.accuracy_score < self.config["word_error"]:
                        word.error_type = "Mispronunciation"
                vowel_spans = [(p, a * FRAME_SECONDS, b * FRAME_SECONDS)
                               for p, (a, b) in zip(phones, local) if p[-1].isdigit()]
                vowels[index] = [b - a for _, a, b in vowel_spans]
                aligned_vowels.append((index, word.word, vowel_spans))
            phone_scores = [p["score"] for word in gop for p in word["phonemes"]]
            if phone_scores:
                result.accuracy_score = sum(phone_scores) / len(phone_scores)
            timings["gop"] = (perf_counter() - step) * 1000
            word_stress, stress_errors, reduction = stress_features(
                aligned_vowels, pitch, intensity, self.config)
            stress = sum(word_stress.values()) / len(word_stress) if word_stress else None
            # Scripted evaluations can supply a transcript without ASR timestamps.
            if not words and result.words:
                words = [(w["index"], w["word"], w["start"], w["end"]) for w in alignment]
        result.fluency_score, fluency = measure(words, self.config)
        result.prosody_score, prosody, errors, flags = measure_prosody(
            words, pitch, self.config, vowels or None, stress, reduction)
        for index, error in errors.items():
            if result.words[index].error_type is None:
                result.words[index].error_type = error
        if reference:
            words_out = []
            previous = 0
            for index, word in enumerate(reference):
                if index in matches:
                    observed = matches[index]
                    words_out.extend(result.words[previous:observed + 1])
                    previous = observed + 1
                else:
                    words_out.append(SimpleNamespace(word=word, accuracy_score=0, error_type="Omission", phonemes=[]))
            result.words = words_out + result.words[previous:]
        scores = dict(accuracy=result.accuracy_score, fluency=result.fluency_score, prosody=result.prosody_score)
        weights = self.config["pronunciation_weights"]
        result.pronunciation_score = weighted(scores, weights) if all(x is not None for x in scores.values()) else None
        timings["total"] = (perf_counter() - started) * 1000
        logger.debug("Pronunciation timings (ms): %s", timings)
        result.raw_response.update(
            phoneme_model=model.name if model else None, alignment=alignment, gop=gop,
            stress_errors=stress_errors, word_stress=word_stress, fluency_features=fluency,
            prosody_features=prosody, flags=flags, timings_ms=timings,
            evidence_available=any(score is not None for score in scores.values()),
        )
        calibrated = bool(model and self.config.get("calibrated")
                          and self.config.get("phoneme_model") == model.name
                          and all(self.config.get("pcc", {}).get(metric) is not None
                                  and self.config["pcc"][metric] >= threshold
                                  for metric, threshold in self.config["pcc_gate"].items()))
        result.raw_response.update(calibrated=calibrated, diagnostic_only=not calibrated)
        if model:
            result.raw_response.pop("limitations", None)
        return result
