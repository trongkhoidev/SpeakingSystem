"""IELTS scoring service implementing official scoring formulas."""

import logging
from typing import Optional, Tuple
from app.models.assessment import BandScores

logger = logging.getLogger(__name__)


# Defined pronunciation formula (Jira LEXI-39):
#   Score_Pron = 0.6 × Accuracy + 0.2 × Fluency + 0.2 × Prosody   (all inputs 0-100)
PRON_WEIGHTS = (0.6, 0.2, 0.2)


class ScoringService:
    """Service for calculating IELTS band scores."""
    
    # IELTS Band conversion table (0-100 to 0-9)
    BAND_THRESHOLDS = {
        90: 9.0,
        86: 8.5,
        83: 8.0,
        80: 7.5,
        75: 7.0,
        71: 6.5,
        67: 6.0,
        63: 5.5,
        59: 5.0,
        55: 4.5,
        51: 4.0,
        40: 3.5,
        30: 3.0,
        20: 2.0,
        10: 1.0,
        0: 0.0,
    }
    
    @staticmethod
    def pronunciation_raw_score(
        accuracy_score: Optional[float],
        fluency_score: Optional[float],
        prosody_score: Optional[float],
    ) -> Optional[float]:
        """
        Weighted 0-100 pronunciation score: 0.6 × Accuracy + 0.2 × Fluency + 0.2 × Prosody.

        Returns None when any input is missing. Missing evidence is not a zero.
        """
        if accuracy_score is None or fluency_score is None or prosody_score is None:
            return None
        w_acc, w_flu, w_pros = PRON_WEIGHTS
        return w_acc * accuracy_score + w_flu * fluency_score + w_pros * prosody_score

    @staticmethod
    def calculate_pronunciation_band(
        accuracy_score: Optional[float],
        fluency_score: Optional[float],
        prosody_score: Optional[float],
    ) -> Optional[float]:
        """
        Pronunciation band (0-9) from the defined formula.

        Returns None when the transcription gave no evidence for one of the inputs.
        """
        raw = ScoringService.pronunciation_raw_score(accuracy_score, fluency_score, prosody_score)
        if raw is None:
            return None
        return ScoringService._convert_to_band(raw)

    @staticmethod
    def calculate_fluency_coherence(
        prosody_score: float,
        completeness_score: float,
        word_count: int,
        logical_flow_assessment: float
    ) -> float:
        """
        Calculate Fluency & Coherence band.
        
        Args:
            prosody_score: From Azure (0-100)
            completeness_score: From Azure (0-100)
            word_count: Number of words in response
            logical_flow_assessment: Subjective assessment (0-100)
        
        Returns:
            Fluency & Coherence band (0-9)
        """
        
        # IELTS requires 40-150 words per response (rough guideline)
        completeness_factor = min(100, (word_count / 150) * 100)
        
        weighted_score = (
            0.3 * prosody_score +
            0.3 * completeness_score +
            0.2 * completeness_factor +
            0.2 * logical_flow_assessment
        )
        
        return ScoringService._convert_to_band(weighted_score)
    
    @staticmethod
    def calculate_overall_band(band_scores: BandScores) -> float:
        """
        Overall IELTS band: average of FC, LR, GRA and PRON, then IELTS rounding.

        A criterion with no evidence (pronunciation None) is left out of the average,
        not counted as 0.
        """
        scores = [
            band_scores.fluency_coherence,
            band_scores.lexical_resource,
            band_scores.grammatical_accuracy,
        ]
        if band_scores.pronunciation is not None:
            scores.append(band_scores.pronunciation)
        return ScoringService._round_ielts(sum(scores) / len(scores))

    @staticmethod
    def _convert_to_band(percentage_score: float) -> float:
        """
        Convert percentage score (0-100) to IELTS band (0-9).
        
        Uses threshold-based conversion following approximate IELTS scale.
        
        Args:
            percentage_score: Score from 0-100
        
        Returns:
            Band score from 0-9
        """
        
        for threshold, band in sorted(ScoringService.BAND_THRESHOLDS.items(), reverse=True):
            if percentage_score >= threshold:
                return band
        
        return 0.0
    
    @staticmethod
    def _round_ielts(score: float) -> float:
        """
        Apply IELTS rounding rules.
        
        - 0.0 to 0.25: round down
        - 0.25 to 0.75: round to 0.5
        - 0.75 to 1.0: round up
        
        Args:
            score: Score with decimals
        
        Returns:
            IELTS standard rounded score
        """
        
        integer_part = int(score)
        decimal_part = score - integer_part
        
        if decimal_part < 0.25:
            return float(integer_part)
        elif decimal_part < 0.75:
            return float(integer_part) + 0.5
        else:
            return float(integer_part + 1)
    
    @staticmethod
    def generate_band_feedback(band_scores: BandScores) -> str:
        """
        Generate human-readable feedback based on band scores.
        
        Args:
            band_scores: BandScores object
        
        Returns:
            Feedback string
        """
        
        feedback_parts = []
        
        if band_scores.pronunciation is not None and band_scores.pronunciation < 5.0:
            feedback_parts.append(
                f"Pronunciation needs improvement ({band_scores.pronunciation}/9). "
                "Focus on vowel sounds and word stress."
            )
        
        if band_scores.lexical_resource < 5.5:
            feedback_parts.append(
                f"Vocabulary range is limited ({band_scores.lexical_resource}/9). "
                "Try to use more sophisticated expressions."
            )
        
        if band_scores.grammatical_accuracy < 5.5:
            feedback_parts.append(
                f"Grammar accuracy needs work ({band_scores.grammatical_accuracy}/9). "
                "Pay attention to tense consistency and subject-verb agreement."
            )
        
        if band_scores.fluency_coherence < 5.5:
            feedback_parts.append(
                f"Fluency and coherence could be stronger ({band_scores.fluency_coherence}/9). "
                "Use linking words and speak more naturally."
            )
        
        if not feedback_parts:
            feedback_parts.append("Strong performance across all criteria!")
        
        return " ".join(feedback_parts)
