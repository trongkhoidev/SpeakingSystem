import re
from functools import lru_cache

import cmudict

PUNCTUATION = ".,?!;:"
FILLERS = frozenset({"um", "uh", "er", "ah", "erm", "hmm", "mm"})


def normalize(word):
    return word.strip().lower().replace("’", "'").strip(PUNCTUATION + '"“”')


@lru_cache(maxsize=1)
def dictionary():
    return cmudict.dict()


def pronounce(word) -> list[str] | None:
    variants = dictionary().get(normalize(word))
    return variants[0] if variants else None


def syllables(word):
    phones = pronounce(word)
    if phones:
        return sum(phone[-1].isdigit() for phone in phones)
    return max(1, len(re.findall("[aeiouy]+", normalize(word))))
