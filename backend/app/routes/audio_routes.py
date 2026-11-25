from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.sqlalchemy_models import PracticeAnswer, PracticeSession, User
from app.routes.auth_routes import get_current_user
from app.services.blob_service import BlobService
from app.utils.guards import principal_id

router = APIRouter(prefix="/audio", tags=["audio"])
blob_service = BlobService()


@router.get("/{answer_id}")
def get_audio_playback_url(
    answer_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Generates a signed URL for audio playback."""
    answer = db.query(PracticeAnswer).filter(PracticeAnswer.id == answer_id).first()
    if not answer:
        raise HTTPException(status_code=404, detail="Answer not found")

    # Ownership is checked through the parent session.
    session = db.query(PracticeSession).filter(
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
