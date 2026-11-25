"""LLM port, adapters and configured registry."""
import json
from typing import Protocol

from app.infra.config import settings
from app.infra.assessment_metrics import current_metrics, record_llm_usage
from app.integrations.clients import gemini_client, openai_client
from app.resilience import ProviderError, external_call


class LLMProvider(Protocol):
    model: str

    async def generate(self, prompt: str) -> str: ...


class OpenAIProvider:
    name = "openai"
    base_url = None

    def __init__(self):
        suffix = self.name.upper()
        self.api_key = getattr(settings, f"{suffix}_API_KEY")
        self.model = getattr(settings, f"LLM_MODEL_{suffix}")

    async def generate(self, prompt: str) -> str:
        response = await openai_client(self.api_key, self.base_url).chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3,
        )
        if response.usage:
            record_llm_usage(self.name, self.model, response.usage.prompt_tokens, response.usage.completion_tokens)
        return response.choices[0].message.content or ""


class DeepSeekProvider(OpenAIProvider):
    name = "deepseek"
    base_url = "https://api.deepseek.com"


class GroqProvider(OpenAIProvider):
    name = "groq"
    base_url = "https://api.groq.com/openai/v1"


class GeminiProvider:
    def __init__(self):
        self.api_key = settings.GEMINI_API_KEY
        self.model = settings.LLM_MODEL_GEMINI

    async def generate(self, prompt: str) -> str:
        response = await gemini_client(self.api_key).models.generate_content(
            model=self.model, contents=prompt,
            config={"temperature": 0.2, "response_mime_type": "application/json"},
        )
        if response.usage_metadata:
            usage = response.usage_metadata
            record_llm_usage("gemini", self.model, usage.prompt_token_count, usage.candidates_token_count)
        return response.text or ""


PROVIDERS = {
    "gemini": GeminiProvider,
    "openai": OpenAIProvider,
    "deepseek": DeepSeekProvider,
    "groq": GroqProvider,
}


def provider_names() -> list[str]:
    return list(dict.fromkeys(name.strip().lower() for name in settings.LLM_PROVIDERS.split(",") if name.strip()))


async def generate_json(prompt: str, schema=None) -> dict:
    failures = []
    for name in provider_names():
        adapter = PROVIDERS.get(name)
        provider = adapter() if adapter else None
        if not provider or not provider.api_key:
            continue
        try:
            for attempt in range(2):
                raw = await external_call.run(name, lambda: provider.generate(prompt), timeout=settings.LLM_TIMEOUT_SECONDS)
                try:
                    value = json.loads(raw)
                    if not isinstance(value, dict):
                        raise ValueError("Expected JSON object")
                    if schema:
                        value = schema.model_validate(value).model_dump(exclude_unset=True)
                    if metrics := current_metrics.get():
                        metrics.measures.update(llm_provider=name, llm_model=provider.model)
                    return value
                except ValueError:
                    if attempt:
                        raise ProviderError(502, "AI provider returned invalid feedback.") from None
                    continue
        except ProviderError as error:
            failures.append(error)
    if failures:
        raise next((error for error in failures if error.status_code == 504), failures[-1])
    raise ProviderError(503, "No configured linguistic provider is available.", 1)
