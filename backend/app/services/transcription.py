"""Choose the speech-to-text provider from settings (TRANSCRIPTION_PROVIDER)."""

from app.core.config import settings
from app.services.local_whisper_service import LocalWhisperService
from app.services.whisper_service import WhisperService

PROVIDERS = {
    "local": LocalWhisperService,
    "openai": WhisperService,
}


def create_transcriber():
    name = settings.TRANSCRIPTION_PROVIDER.strip().lower()
    try:
        provider_class = PROVIDERS[name]
    except KeyError:
        raise ValueError(
            f"Unknown TRANSCRIPTION_PROVIDER {name!r}; expected one of: {', '.join(PROVIDERS)}"
        ) from None
    return provider_class()
