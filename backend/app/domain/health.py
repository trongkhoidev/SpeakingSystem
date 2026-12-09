"""Readiness checks for SQL Server, configuration and observed provider circuits."""
import asyncio

from app.infra.config import settings
from app.infra.db import probe_database
from app.integrations.embedding import PROVIDERS as EMBEDDERS
from app.integrations.llm import PROVIDERS as LLMS, provider_names
from app.integrations.stt import PROVIDERS as TRANSCRIBERS
from app.resilience import external_call


def _configured(names, registry):
    return any(
        name in registry and getattr(settings, f"{name.upper()}_API_KEY", None) and not external_call.degraded(name)
        for name in names
    )


async def readiness(migration_ok):
    name = settings.TRANSCRIPTION_PROVIDER.strip().lower()
    stt_configured = name in TRANSCRIBERS and (
        TRANSCRIBERS[name]().configured and not external_call.degraded(name)
    )
    ai = (
        stt_configured
        and _configured(provider_names(), LLMS)
        and _configured((name.strip().lower() for name in settings.EMBEDDING_PROVIDERS.split(",")), EMBEDDERS)
    )
    db = False
    if migration_ok:
        try:
            await asyncio.wait_for(asyncio.to_thread(probe_database), 2)
            db = True
        except Exception:
            pass
    return {"status": "ready" if db and ai else "degraded", "database": db, "providers": ai}
