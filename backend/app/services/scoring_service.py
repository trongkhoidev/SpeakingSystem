"""IELTS scoring service implementing official scoring formulas."""

import logging
from app.models.assessment import BandScores

logger = logging.getLogger(__name__)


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
    def calculate_pronunciation_band(
        accuracy_score: float,
        fluency_score: float,
        prosody_score: float
    ) -> float:
        """
        Calculate pronunciation band using weighted formula.
        
        Formula: Score_Pron = 0.6 × S_Acc + 0.2 × S_Flu + 0.2 × S_Pros
        
        All input scores should be 0-100 scale.
        Output is 0-9 band scale.
        
        Args:
            accuracy_score: Accuracy percentage (0-100)
            fluency_score: Fluency percentage (0-100)
            prosody_score: Prosody percentage (0-100)
        
        Returns:
            Pronunciation band score (0-9)
        """
        
        # Apply weighted formula
        weighted_score = (
            0.6 * accuracy_score +
            0.2 * fluency_score +
            0.2 * prosody_score
        )
        
        # Convert 0-100 to 0-9 band
        return ScoringService._convert_to_band(weighted_score)
    
    @staticmethod
    def calculate_overall_band(band_scores: BandScores) -> float:
        """
        Calculate overall IELTS band from 4 criteria.
        
        According to IELTS guidelines, overall band is averaged from:
        - Fluency & Coherence
        - Lexical Resource
        - Grammatical Accuracy
        - Pronunciation
        
        Then rounded using IELTS rules (0.5 rounds to 1, 6.5 rounds to 7).
        
        Args:
            band_scores: BandScores object with all 4 criteria
        
        Returns:
            Overall band (0-9)
        """
        
        # Access attributes correctly from BandScores model
        average = (
            band_scores.fluency_coherence +
            band_scores.lexical_resource +
            band_scores.grammatical_accuracy +
            band_scores.pronunciation
        ) / 4
        
        # IELTS rounding rules
        return ScoringService._round_ielts(average)
    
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
    
