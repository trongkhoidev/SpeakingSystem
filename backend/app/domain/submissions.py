"""Speech processing routes."""
from app.infra.db.repositories import select_rows
import logging
from typing import Optional
from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.infra.config import settings


from app.infra.db.models import PracticeSession
from app.domain.assessment import AssessmentService
from app.domain.linguistic import LLMService
from app.domain.wallet import TokenService
from app.domain.guest_trial import TrialService
from app.domain.guards import is_guest, principal_id, read_audio_upload, require_registered_user

logger = logging.getLogger(__name__)

assessment_service = AssessmentService()

llm_service = LLMService()

EXPLAINABLE_CRITERIA = {"fluency_coherence", "lexical_resource", "grammatical_accuracy", "pronunciation"}

def _discard_practice_session(db: Session, session_id: Optional[str]) -> None:
    """Remove the placeholder session created for a recording that failed to assess."""
    if session_id is None:
        return
    db.rollback()
    select_rows(db, PracticeSession).filter(PracticeSession.id == session_id).delete(synchronize_session=False)
    db.commit()

async def assess_speech(audio_file, question_id, question_text, mode, custom_question_id, current_user, db):
    """
    Main assessment endpoint.
    Whisper transcript → Gatekeeper → acoustic diagnostics → LLM → Scoring.

    Tokens (or guest trial points) are charged only after the assessment succeeds.
    """
    audio = await read_audio_upload(audio_file)
    owner = principal_id(current_user)
    guest = is_guest(current_user)

    if guest:
        trial_key = current_user["fingerprint"]
        if not TrialService.can_practice(db, trial_key):
            raise HTTPException(
                status_code=403,
                detail="Guest trial quota reached. Please sign in with Google to continue."
            )
        cost = 0
    else:
        wallet = TokenService.get_or_create_wallet(db, current_user)
        cost = int(TokenService.get_effective_plan(db, wallet.plan_code)["practice_cost"])
        TokenService.require_balance(db, current_user, cost)

    session_id = None
    if not guest:
        practice_session = PracticeSession(user_id=owner)
        db.add(practice_session)
        db.commit()
        db.refresh(practice_session)
        session_id = str(practice_session.id)

    try:
        result = await assessment_service.run_assessment_pipeline(
            audio_data=audio,
            audio_filename=audio_file.filename or "audio.webm",
            question_text=question_text,
            user_id=owner,
            question_id=question_id,
            session_id=session_id,
            custom_question_id=custom_question_id,
            db=None if guest else db,
        )
    except HTTPException:
        _discard_practice_session(db, session_id)
        raise
    except Exception:
        _discard_practice_session(db, session_id)
        logger.error("Speech assessment failed", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not assess this recording. Please try again.")

    if guest:
        TrialService.increment_practice(db, trial_key)
    else:
        TokenService.consume_tokens(db, current_user, cost)
    return result

class ExplainMoreRequest(BaseModel):
    """Request model for the Explain More endpoint."""
    answer_id: str = Field(max_length=64)
    criterion: str = Field(max_length=40)  # one of EXPLAINABLE_CRITERIA
    original_reasoning: str = Field(max_length=4000)
    transcript: str = Field(max_length=8000)

async def explain_more(request, current_user, db):
    """
    Deeper AI analysis for one criterion. Paid per call (settings.EXPLAIN_MORE_COST),
    and only for registered users, so it cannot be used as free LLM access.
    """
    require_registered_user(current_user)
    if request.criterion not in EXPLAINABLE_CRITERIA:
        raise HTTPException(status_code=400, detail="Unknown criterion")

    cost = settings.EXPLAIN_MORE_COST
    TokenService.require_balance(db, current_user, cost)
    try:
        result = await llm_service.explain_more(
            criterion=request.criterion,
            original_reasoning=request.original_reasoning,
            transcript=request.transcript,
        )
    except HTTPException:
        raise
    except Exception:
        logger.error("Explain more failed", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not generate the explanation. Please try again.")

    TokenService.consume_tokens(db, current_user, cost)
    return result

def get_trial_status(current_user, db):
    """Check remaining trial uses for a guest."""
    if not is_guest(current_user):
        raise HTTPException(status_code=400, detail="Trial status is only available for guest users.")
    return TrialService.get_status(db, current_user["fingerprint"])
