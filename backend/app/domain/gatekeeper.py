"""Determine relevance using inexpensive embeddings before linguistic grading."""
import math
from app.infra.config import settings
from app.integrations.embedding import Embedder, EmbeddingService
from app.resilience import ProviderError


class GatekeeperService:
    def __init__(self, embedder: Embedder | None = None):
        self.embedder = embedder or EmbeddingService()

    async def check_relevance(self, question: str, transcript: str) -> tuple[bool, int]:
        if len(transcript.strip()) < 10:
            return False, 0
        try:
            question_vector, answer_vector = await self.embedder.embed([question, transcript])
            similarity = sum(a * b for a, b in zip(question_vector, answer_vector, strict=True))
            similarity /= math.hypot(*question_vector) * math.hypot(*answer_vector)
            if not math.isfinite(similarity):
                raise ValueError("Invalid embedding")
        except (TypeError, ValueError, ZeroDivisionError):
            raise ProviderError(503, "Relevance service is unavailable. Please retry.", 1) from None
        return similarity >= settings.RELEVANCE_SIMILARITY_THRESHOLD, int(max(0, min(1, similarity)) * 100)
