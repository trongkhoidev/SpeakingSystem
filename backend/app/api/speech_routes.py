"""HTTP routes for speech."""
from typing import Optional
from fastapi import APIRouter, Depends, File, Form, UploadFile, Header
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import submissions
from app.domain.assessment_contracts import IELTSAssessmentResult
from app.domain.submissions import ExplainMoreRequest
from app.domain.submissions import TokenService
from app.domain.submissions import assessment_service
from app.domain.submissions import llm_service

router = APIRouter(prefix="/speech", tags=["speech"])


@router.post('/assess', response_model=IELTSAssessmentResult)
async def assess_speech(
    audio_file: UploadFile = File(...),
    question_id: str = Form(...),
    question_text: str = Form(...),
    mode: str = Form('practice'),
    custom_question_id: Optional[str] = Form(None),
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
):
    return await submissions.assess_speech(audio_file, question_id, question_text, mode, custom_question_id, current_user, db, idempotency_key)


@router.post('/explain-more')
async def explain_more(
    request: ExplainMoreRequest,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return await submissions.explain_more(request, current_user, db)


@router.get('/trial-status')
def get_trial_status(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Check remaining trial uses for a guest."""
    return submissions.get_trial_status(current_user, db)
