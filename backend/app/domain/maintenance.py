"""Bounded in-process reconciliation of expired holds and pending audio."""
import asyncio
import logging

from app.domain.wallet import TokenService
from app.infra.db import SessionLocal
from app.infra.db.repositories import assessments, wallet
from app.integrations.storage import BlobService

logger = logging.getLogger(__name__)


def _release_holds():
    with SessionLocal() as db:
        users = wallet.expired_users(db)
        db.rollback()
        for user in users:
            wallet_row = TokenService.lock_wallet(db, user)
            TokenService.release_expired(db, wallet_row)
            db.commit()


def _pending():
    with SessionLocal() as db:
        return assessments.pending_audio(db, 4)


def _audio_payload(test, answer_id):
    with SessionLocal() as db:
        answer = assessments.answer(db, answer_id, test=test)
        if answer and answer.audio_status == "pending":
            return answer.audio_pending_data, answer.audio_blob_url
    return None


def _mark_stored(test, answer_id):
    with SessionLocal() as db:
        answer = assessments.answer(db, answer_id, test=test)
        if answer and answer.audio_status == "pending":
            answer.audio_status = "stored"
            answer.audio_pending_data = None
            db.commit()


async def retry_audio_upload(test, answer_id, blob=None):
    payload = await asyncio.to_thread(_audio_payload, test, answer_id)
    if not payload or payload[0] is None:
        return False
    storage = blob or BlobService()
    if await storage.store(*payload):
        await asyncio.to_thread(_mark_stored, test, answer_id)
        return True
    return False


async def maintain_pending_work():
    storage = BlobService()
    while True:
        try:
            await asyncio.to_thread(_release_holds)
            if storage.configured:
                pending = await asyncio.to_thread(_pending)
                await asyncio.gather(*(retry_audio_upload(test, key, storage) for test, key in pending))
        except Exception as error:
            logger.warning("pending_work_retry_deferred", extra={"error_type": type(error).__name__})
        await asyncio.sleep(5)
