import json
from math import isfinite
from pathlib import Path

from .lexicon import FILLERS, PUNCTUATION, normalize, syllables

DEFAULTS = json.loads(Path(__file__).with_name("calibration.json").read_text())


def scaled(value, low, high):
    return 100 * min(1, max(0, (value - low) / (high - low)))


def weighted(scores, weights):
    available = [key for key in weights if scores.get(key) is not None and weights[key] > 0]
    return (sum(scores[key] * weights[key] for key in available)
            / sum(weights[key] for key in available)) if available else None


def timed_words(words):
    for index, word in enumerate(words):
        start, end = word.get("start"), word.get("end")
        if (isinstance(start, (float, int)) and isinstance(end, (float, int))
                and isfinite(start) and isfinite(end) and 0 <= start < end):
            yield index, word["word"].strip(), start, end


def gaps(words):
    return [max(0, current[2] - previous[3]) for previous, current in zip(words, words[1:])]


def measure(words, config):
    if len(words) < config["minimum_words"]:
        return None, {}
    pauses = gaps(words)
    count = len(words)
    syllable_count = sum(syllables(word) for _, word, _, _ in words)
    splits = [gap for gap in pauses if gap >= config["pause"]]
    speaking = max(word[3] for word in words) - words[0][2] - sum(splits)
    ar = syllable_count / speaking if speaking > 0 else None
    mlr = syllable_count / (len(splits) + 1)
    mid = 10 * sum(gap >= config["mid_pause"] and not word.endswith(tuple(PUNCTUATION))
                   for (_, word, _, _), gap in zip(words, pauses)) / count
    long = sum(gap >= config["long_pause"] for gap in pauses)
    normalized = [normalize(word) for _, word, _, _ in words]
    fillers = sum(word in FILLERS for word in normalized)
    repeats = sum(a == b for a, b in zip(normalized, normalized[1:]))
    filler_rate = 100 * (fillers + repeats) / count
    low, target_low, target_high, high = config["ar"]
    long_weight, filler_weight = config["disfluency_penalties"]
    scores = {
        "ar": min(scaled(ar, low, target_low), scaled(ar, high, target_high)) if ar is not None else None,
        "mlr": scaled(mlr, 0, config["mlr_target"]),
        "midclause": scaled(mid, config["mid_pause_limit"], 0),
        "disfluency": max(0, 100 - long_weight * long - filler_weight * filler_rate),
    }
    return weighted(scores, config["fluency_weights"]), {
        "articulation_rate": ar, "mean_length_of_run": mlr, "mid_clause_pause_rate": mid,
        "long_pauses": long, "filler_rate": filler_rate, "scores": scores,
    }
