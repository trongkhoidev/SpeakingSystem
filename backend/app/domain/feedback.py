"""Format provider-neutral evidence for the transcript contract."""


def color_words(word_details) -> list[dict]:
    tokens = []
    for detail in word_details:
        score = detail.accuracy_score
        color = "neutral" if score is None else "green" if score >= 80 else "amber" if score >= 60 else "red"
        tokens.append({
            "word": detail.word,
            "color": color,
            "accuracy_score": score,
            "error_type": detail.error_type,
            "note": "Chưa có bằng chứng âm học cho từ này." if score is None else None,
            "phonemes": [
                {"phoneme": phoneme.phoneme, "accuracy_score": phoneme.accuracy_score, "error_type": phoneme.errortype,
                 "heard": getattr(phoneme, "heard", None)}
                for phoneme in detail.phonemes
            ],
        })
    return tokens
