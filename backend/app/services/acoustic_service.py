"""Low-cost acoustic diagnostics derived from Whisper timing evidence.

These values keep the legacy response contract working. They are diagnostic
proxies, not Azure-equivalent phoneme or official IELTS pronunciation scores.
"""

from types import SimpleNamespace


class AcousticService:
    @staticmethod
    def assess(transcription, fallback_duration: float):
        words = transcription.words or []
        duration = transcription.duration or fallback_duration
        pauses = []
        for previous, current in zip(words, words[1:]):
            gap = max(0.0, float(current.get("start", 0)) - float(previous.get("end", 0)))
            if gap >= 0.3:
                pauses.append(gap)

        pause_ratio = min(1.0, sum(pauses) / duration) if duration > 0 else 1.0
        long_pauses = sum(gap >= 1.0 for gap in pauses)
        words_per_minute = len(words) / duration * 60 if duration > 0 else 0.0
        evidence_available = bool(words and transcription.confidence > 0)
        # The recommended gpt-transcribe model does not currently return word
        # timestamps. Keep the legacy numeric UI stable at its former fallback
        # value while making the missing evidence explicit in metadata.
        clarity = round(transcription.confidence * 100, 2) if evidence_available else 65.0
        timing = (
            round(max(0.0, 100.0 - pause_ratio * 100.0 - long_pauses * 4.0), 2)
            if evidence_available else 65.0
        )

        word_details = [SimpleNamespace(
            word=word["word"],
            accuracy_score=round(float(word.get("probability") or 0.0) * 100, 2),
            error_type=None,
            phonemes=[],
        ) for word in words]
        raw = {
            "provider": transcription.provider,
            "model": transcription.model,
            "diagnostic_only": True,
            "calibrated": False,
            "evidence_available": evidence_available,
            "limitations": (
                "ASR confidence and timing are not phoneme-level pronunciation assessment."
            ),
            "asr_confidence": transcription.confidence,
            "words_per_minute": round(words_per_minute, 1) if words else None,
            "pause_ratio": round(pause_ratio, 3),
            "long_pauses": long_pauses,
            "segments": transcription.segments,
        }
        return SimpleNamespace(
            accuracy_score=clarity,
            fluency_score=timing,
            prosody_score=timing,
            pronunciation_score=round(clarity * 0.7 + timing * 0.3, 2),
            completeness_score=100.0,
            words=word_details,
            raw_response=raw,
        )
