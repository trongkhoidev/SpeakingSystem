import numpy as np


def _states(labels, blank):
    states = np.full(2 * len(labels) + 1, blank, dtype=int)
    states[1::2] = labels
    skip = np.zeros(len(states), dtype=bool)
    skip[3::2] = states[3::2] != states[1:-2:2]
    return states, skip


def forward_batch(logp, sequences, blank):
    """Evaluate sequences of the same length together."""
    states, skip = map(np.stack, zip(*(_states(labels, blank) for labels in sequences)))
    scores = np.full(states.shape, -np.inf)
    scores[:, 0] = 0
    for frame in logp:
        step = scores.copy()
        step[:, 1:] = np.logaddexp(step[:, 1:], scores[:, :-1])
        step[:, 2:] = np.logaddexp(step[:, 2:], np.where(skip[:, 2:], scores[:, :-2], -np.inf))
        scores = step + frame[states]
    return np.logaddexp(scores[:, -2], scores[:, -1]) if states.shape[1] > 1 else scores[:, 0]


def ctc_forward(logp, labels, blank):
    return float(forward_batch(logp, [labels], blank)[0])


def ctc_align(logp, labels, blank):
    if not len(labels) or not len(logp):
        return []
    states, skip = _states(labels, blank)
    scores = np.full(len(states), -np.inf)
    scores[0] = 0
    history = np.empty((len(logp), len(states)), dtype=np.int8)
    indices = np.arange(len(states))
    for time, frame in enumerate(logp):
        options = np.stack((scores, np.r_[-np.inf, scores[:-1]],
                            np.where(skip, np.r_[-np.inf, -np.inf, scores[:-2]], -np.inf)))
        moves = options.argmax(axis=0)
        history[time] = moves
        scores = options[moves, indices] + frame[states]
    state = len(states) - 2 + int(scores[-1] > scores[-2])
    if not np.isfinite(scores[state]):
        return []
    first = np.empty(len(labels), dtype=int)
    last = np.empty(len(labels), dtype=int)
    for time in range(len(logp) - 1, -1, -1):
        move = history[time, state]
        if state % 2:
            phone = state // 2
            if time == len(logp) - 1 or next_state != state:
                last[phone] = time + 1
            first[phone] = time
        next_state = state
        state -= int(move)
    # Keep leading and trailing silence outside the alignment.
    boundaries = [(int(left) + int(right)) // 2 for left, right in zip(last[:-1], first[1:])]
    edges = [int(first[0]), *boundaries, int(last[-1])]
    return list(zip(edges, edges[1:]))
