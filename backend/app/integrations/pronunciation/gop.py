from types import SimpleNamespace

import numpy as np
from scipy.special import expit

from .ctc import forward_batch


def score_word(logp, phones, vocabulary, blank, config, restrict=False):
    labels = [vocabulary[phone] for phone in phones]
    substitutions, deletions, candidates = [], [], []
    for index, phone in enumerate(phones):
        nearby = {peer for group in config.get("confusion_groups", []) if phone in group.split()
                  for peer in group.split()} if restrict else vocabulary.keys()
        others = [peer for peer in vocabulary if peer != phone and peer in nearby]
        candidates.append(others)
        substitutions.extend(labels[:index] + [vocabulary[peer]] + labels[index + 1:] for peer in others)
        deletions.append(labels[:index] + labels[index + 1:])
    scores = forward_batch(logp, [labels, *substitutions], blank)
    if not np.isfinite(scores[0]):
        return [], []
    deleted = forward_batch(logp, deletions, blank)
    slope, intercept = config["gop_sigmoid"]
    details, raw = [], []
    offset = 1
    for index, (phone, others) in enumerate(zip(phones, candidates)):
        alternatives = scores[offset:offset + len(others)]
        offset += len(others)
        best = int(np.argmax(alternatives)) if others else None
        substitute = alternatives[best] if best is not None else -np.inf
        omission = deleted[index] >= substitute
        margin = float(scores[0] - max(deleted[index], substitute))
        if not np.isfinite(margin):
            return [], []
        score = float(100 * expit(slope * margin + intercept))
        error = heard = None
        if score < config["phone_error"]:
            error = "Omission" if omission else "Mispronunciation"
            if not omission:
                heard = others[best]
        details.append(SimpleNamespace(phoneme=phone, accuracy_score=score, errortype=error, heard=heard))
        raw.append(dict(phoneme=phone, score=score, heard=heard, gop=margin, error_type=error))
    return details, raw
