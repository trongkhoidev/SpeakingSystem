import io
import wave

import numpy as np
import parselmouth

from .fluency import gaps, scaled, weighted
from .lexicon import PUNCTUATION, syllables

SAMPLE_RATE = 16000


def waveform(audio):
    with wave.open(io.BytesIO(audio), "rb") as wav:
        if (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) != (SAMPLE_RATE, 1, 2):
            raise ValueError("Expected 16 kHz mono PCM16 WAV")
        return np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2").astype(np.float32) / 32768


def tracks(samples, config):
    empty = (np.array([]), np.array([]))
    floor, ceiling = config["pitch_range"]
    if len(samples) / SAMPLE_RATE < 6 / floor or not np.any(samples):
        return empty, empty
    sound = parselmouth.Sound(samples, SAMPLE_RATE)
    pitch = sound.to_pitch(time_step=config["pitch_step"], pitch_floor=floor, pitch_ceiling=ceiling)
    hz = pitch.selected_array["frequency"]
    voiced = hz > 0
    f0 = 12 * np.log2(hz[voiced] / np.median(hz[voiced])) if voiced.any() else hz[voiced]
    intensity = sound.to_intensity(minimum_pitch=floor, time_step=config["pitch_step"])
    return (pitch.xs()[voiced], f0), (intensity.xs(), intensity.values[0])


def mean_over(track, start, end):
    times, values = track
    selected = values[(times >= start) & (times < end)]
    return float(selected.mean()) if selected.size else None


def npvi(runs):
    pairs = [abs(a - b) / ((a + b) / 2) for run in runs for a, b in zip(run, run[1:]) if a + b > 0]
    return 100 * sum(pairs) / len(pairs) if pairs else None


def measure(words, pitch, config, vowels=None, stress=None, reduction=None):
    errors = {}
    pauses = gaps(words)
    for previous, current, gap in zip(words, words[1:], pauses):
        if gap >= config["mid_pause"] and not previous[1].endswith(tuple(PUNCTUATION)):
            errors[current[0]] = "UnexpectedBreak"
        elif previous[1].endswith((".", "?", "!")) and gap < config["missing_break"]:
            errors[current[0]] = "MissingBreak"
    break_score = 100 * (1 - len(errors) / len(pauses)) if pauses else None
    runs = [[]]
    for position, (index, word, start, end) in enumerate(words):
        if position and pauses[position - 1] >= config["pause"]:
            runs.append([])
        count = syllables(word)
        if vowels is None:
            if count:
                runs[-1].extend([(end - start) / count] * count)
        elif index in vowels:
            runs[-1].extend(vowels[index])
        elif runs[-1]:
            runs.append([])
    rhythm = npvi(runs)
    rhythm_score = weighted({
        "npvi": scaled(rhythm, *config["rhythm_range"]) if rhythm is not None else None,
        "reduction": scaled(reduction, *config["reduction_range"]) if reduction is not None else None,
    }, config["rhythm_weights"])
    sd = float(pitch[1].std()) if pitch[1].size >= config["voiced_frames"] else None
    scores = {
        "stress": stress, "break": break_score, "rhythm": rhythm_score,
        "intonation": scaled(sd, *config["intonation_range"]) if sd is not None else None,
    }
    return weighted(scores, config["prosody_weights"]), {
        "npvi": rhythm, "pitch_sd": sd, "reduction_ratio": reduction, "scores": scores,
    }, errors, ["Monotone"] if sd is not None and sd < config["monotone"] else []


def stress_features(aligned, pitch, intensity, config):
    from collections import defaultdict

    durations = defaultdict(list)
    by_stress = defaultdict(list)
    for _, _, vowels in aligned:
        for phone, start, end in vowels:
            durations[phone[:-1]].append(end - start)
            by_stress[phone[-1]].append(end - start)
    reduction = (float(np.mean(by_stress["1"]) / np.mean(by_stress["0"]))
                 if by_stress["1"] and by_stress["0"] else None)
    scores, errors = {}, []
    for index, word, vowels in aligned:
        primary = [k for k, (phone, _, _) in enumerate(vowels) if phone.endswith("1")]
        if len(vowels) < 2 or len(primary) != 1:
            continue
        prominence = np.zeros(len(vowels))
        ratios = []
        for phone, start, end in vowels:
            observations = durations[phone[:-1]]
            ratios.append(np.log((end - start) / np.mean(observations))
                          if len(observations) >= config["duration_observations"] else 0)
        features = [ratios, [mean_over(intensity, a, b) for _, a, b in vowels],
                    [mean_over(pitch, a, b) for _, a, b in vowels]]
        usable = [np.asarray(feature, dtype=float) for feature in features if None not in feature]
        if len(usable) < 2 and not any(np.std(feature) > 0 for feature in usable):
            continue
        for feature in usable:
            if feature.std() > 0:
                prominence += (feature - feature.mean()) / feature.std()
        probabilities = np.exp(prominence - prominence.max())
        target = primary[0]
        score = float(100 * probabilities[target] / probabilities.sum())
        scores[index] = score
        heard = int(prominence.argmax())
        if heard != target and score < config["stress_error"]:
            errors.append(dict(word=word, expected_syllable=target + 1, heard_syllable=heard + 1))
    return scores, errors, reduction
