"""Private audio storage with bounded remote operations and read-only SAS."""
import asyncio
from datetime import datetime, timedelta, timezone
from functools import lru_cache
import logging

from azure.storage.blob import BlobServiceClient, BlobSasPermissions, ContentSettings, generate_blob_sas

from app.infra.config import settings
from app.resilience import ProviderError, external_call

logger = logging.getLogger(__name__)


@lru_cache
def _client(connection_string: str):
    return BlobServiceClient.from_connection_string(
        connection_string, retry_total=0, connection_timeout=settings.BLOB_TIMEOUT_SECONDS,
        read_timeout=settings.BLOB_TIMEOUT_SECONDS,
    )


class BlobService:
    @property
    def configured(self) -> bool:
        return bool(settings.AZURE_STORAGE_CONNECTION_STRING)

    def upload_audio(self, audio_data: bytes, filename: str) -> str:
        client = _client(settings.AZURE_STORAGE_CONNECTION_STRING).get_blob_client(settings.AUDIO_STORAGE_BUCKET, filename)
        client.upload_blob(audio_data, overwrite=True, content_settings=ContentSettings(content_type="audio/wav"))
        return filename

    async def store(self, audio: bytes, name: str) -> str | None:
        if not self.configured:
            return None
        try:
            return await external_call.run(
                "azure-blob", lambda: asyncio.to_thread(self.upload_audio, audio, name),
                timeout=settings.BLOB_TIMEOUT_SECONDS, retries=0,
            )
        except ProviderError:
            logger.warning("audio_upload_pending")
            return None

    def get_signed_url(self, blob_name: str) -> str | None:
        if not self.configured or not blob_name:
            return None
        try:
            service = _client(settings.AZURE_STORAGE_CONNECTION_STRING)
            container = settings.AUDIO_STORAGE_BUCKET
            token = generate_blob_sas(
                account_name=service.account_name, container_name=container, blob_name=blob_name,
                account_key=service.credential.account_key, permission=BlobSasPermissions(read=True),
                expiry=datetime.now(timezone.utc) + timedelta(minutes=10),
            )
            return service.get_blob_client(container, blob_name).url + "?" + token
        except Exception:
            logger.warning("audio_signing_failed")
            return None

    async def delete(self, name: str) -> None:
        if not self.configured:
            return
        try:
            blob = _client(settings.AZURE_STORAGE_CONNECTION_STRING).get_blob_client(settings.AUDIO_STORAGE_BUCKET, name)
            await external_call.run(
                "azure-blob", lambda: asyncio.to_thread(blob.delete_blob),
                timeout=settings.BLOB_TIMEOUT_SECONDS, retries=0,
            )
        except (ProviderError, ValueError):
            logger.warning("audio_cleanup_failed")
