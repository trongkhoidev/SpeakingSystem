"""Process-wide SDK clients. SDK retries are disabled in favor of ResilientCall."""
from functools import lru_cache

import httpx
from google import genai
from openai import AsyncOpenAI


@lru_cache
def http_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=90)


@lru_cache
def openai_client(api_key: str, base_url: str | None = None) -> AsyncOpenAI:
    return AsyncOpenAI(api_key=api_key, base_url=base_url, max_retries=0, http_client=http_client())


@lru_cache
def gemini_client(api_key: str):
    return genai.Client(api_key=api_key).aio
