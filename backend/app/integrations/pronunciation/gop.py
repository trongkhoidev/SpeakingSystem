from types import SimpleNamespace

import numpy as np
from scipy.special import expit

from .ctc import forward_batch


def score_word(logp, phones, vocabulary, blank, config):
    labels = [vocabulary[phone] for phone in phones]
    others = [(name, token) for name, token in vocabulary.items()]
    substitutions, deletions = [], []
    for index, label in enumerate(labels):
        substitutions.extend(labels[:index] + [token] + labels[index + 1:]
                             for _, token in others if token != label)
        deletions.append(labels[:index] + labels[index + 1:])
    scores = forward_batch(logp, [labels, *substitutions], blank)
    if not np.isfinite(scores[0]):
        return [], []
    deleted = forward_batch(logp, deletions, blank)
    slope, intercept = config["gop_sigmoid"]
    details, raw = [], []
    for index, (phone, alternatives) in enumerate(zip(phones, scores[1:].reshape(len(labels), -1))):
        best = int(np.argmax(alternatives))
        omission = deleted[index] > alternatives[best]
        margin = float(scores[0] - max(deleted[index], alternatives[best]))
        if not np.isfinite(margin):
            return [], []
        score = float(100 * expit(slope * margin + intercept))
        error = heard = None
        if score < config["phone_error"]:
            error = "Omission" if omission else "Mispronunciation"
            if not omission:
                heard = [name for name, token in others if token != labels[index]][best]
        details.append(SimpleNamespace(phoneme=phone, accuracy_score=score, errortype=error))
        raw.append(dict(phoneme=phone, score=score, heard=heard, gop=margin, error_type=error))
    return details, raw
