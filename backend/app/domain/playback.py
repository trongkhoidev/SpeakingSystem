"""Generate a short-lived playback URL for an owned recording."""
from fastapi import HTTPException

from app.domain.ownership import require_owner
from app.infra.db.repositories import assessments as repo
from app.integrations.storage import BlobService

blob_service = BlobService()


def get_audio_playback_url(answer_id, current_user, db):
    answer = repo.answer(db, answer_id)
    if not answer:
        raise HTTPException(404, "Answer not found")
    require_owner(repo.practice_session(db, answer.session_id), current_user, detail="Answer not found")
    if not answer.audio_blob_url or answer.audio_status in {"pending", "failed"}:
        raise HTTPException(404, "Audio recording not found")
    signed_url = blob_service.get_signed_url(answer.audio_blob_url)
    if not signed_url:
        raise HTTPException(503, "Audio storage is not available", headers={"Retry-After": "5"})
    return {"url": signed_url}
