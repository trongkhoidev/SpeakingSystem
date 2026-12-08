"""Audio processing data models."""

from pydantic import BaseModel, Field
from typing import List


class TranscriptionResponse(BaseModel):
    """Provider-neutral speech-to-text response with recognition evidence."""
    
    transcript: str
    confidence: float
    duration: float  # seconds
    words: List[dict]  # Word-level details if available
    segments: List[dict] = Field(default_factory=list)
    provider: str
    model: str
    raw_response: dict  # Store the provider response for diagnostics
