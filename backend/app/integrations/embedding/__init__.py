"""One low-cost embedding request for the question and transcript."""
from typing import Protocol

from app.infra.config import settings
from app.integrations.clients import gemini_client, openai_client
from app.resilience import ProviderError, external_call


class Embedder(Protocol):
    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class GeminiEmbedding:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not settings.GEMINI_API_KEY:
            raise ProviderError(503, "Relevance service is unavailable.", 1)
        response = await gemini_client(settings.GEMINI_API_KEY).models.embed_content(
            model=settings.EMBEDDING_MODEL_GEMINI, contents=texts,
        )
        return [item.values for item in response.embeddings]


class OpenAIEmbedding:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not settings.OPENAI_API_KEY:
            raise ProviderError(503, "Relevance service is unavailable.", 1)
        response = await openai_client(settings.OPENAI_API_KEY).embeddings.create(
            model=settings.EMBEDDING_MODEL_OPENAI, input=texts,
        )
        return [item.embedding for item in response.data]


PROVIDERS = {"gemini": GeminiEmbedding, "openai": OpenAIEmbedding}


class EmbeddingService:
    async def embed(self, texts: list[str]) -> list[list[float]]:
        for name in settings.EMBEDDING_PROVIDERS.split(","):
            name = name.strip().lower()
            if adapter := PROVIDERS.get(name):
                try:
                    return await external_call.run(
                        name, lambda: adapter().embed(texts), timeout=settings.EMBEDDING_TIMEOUT_SECONDS,
                    )
                except ProviderError:
                    continue
        raise ProviderError(503, "Relevance service is unavailable. Please retry.", 1)
