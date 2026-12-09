"""Choose the speech-to-text provider from settings (TRANSCRIPTION_PROVIDER)."""

from app.infra.config import settings
from app.integrations.stt.contracts import Transcriber
from app.integrations.stt.local import LocalWhisperService
from app.integrations.stt.openai import WhisperService

PROVIDERS = {
    "local": LocalWhisperService,
    "openai": WhisperService,
}


def create_transcriber() -> Transcriber:
    name = settings.TRANSCRIPTION_PROVIDER.strip().lower()
    try:
        provider_class = PROVIDERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown TRANSCRIPTION_PROVIDER {name!r}; expected one of: {', '.join(PROVIDERS)}"
        ) from None
    return provider_class()
