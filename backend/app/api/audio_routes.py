"""HTTP routes for audio."""
from fastapi import APIRouter, Depends
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import playback

router = APIRouter(prefix="/audio", tags=["audio"])


@router.get('/{answer_id}')
def get_audio_playback_url(
    answer_id: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Generates a signed URL for audio playback."""
    return playback.get_audio_playback_url(answer_id, current_user, db)
