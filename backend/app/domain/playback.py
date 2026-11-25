from fastapi import HTTPException
from app.infra.db.repositories import select_rows


from app.infra.db.models import PracticeAnswer, PracticeSession
from app.integrations.storage import BlobService
from app.domain.guards import principal_id

blob_service = BlobService()

def get_audio_playback_url(answer_id, current_user, db):
    """Generates a signed URL for audio playback."""
    answer = select_rows(db, PracticeAnswer).filter(PracticeAnswer.id == answer_id).first()
    if not answer:
        raise HTTPException(status_code=404, detail="Answer not found")

    # Ownership is checked through the parent session.
    session = select_rows(db, PracticeSession).filter(
        PracticeSession.id == answer.session_id,
        PracticeSession.user_id == principal_id(current_user)
    ).first()
    if not session:
        raise HTTPException(status_code=403, detail="Not authorized")

    if not answer.audio_blob_url:
        raise HTTPException(status_code=404, detail="Audio recording not found")

    signed_url = blob_service.get_signed_url(answer.audio_blob_url)
    if not signed_url:
        raise HTTPException(status_code=503, detail="Audio storage is not available")

    return {"url": signed_url}
