"""HTTP routes for test."""
from typing import List
from fastapi import APIRouter, Depends, File, Form, UploadFile, Header
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import test_sessions
from app.domain.assessment_contracts import IELTSAssessmentResult
from app.domain.contracts import ExamSet as ExamSetSchema, TestSession as TestSessionSchema, TestSessionCreate, TestStartResponse
from app.domain.test_sessions import TokenService
from app.domain.test_sessions import TestService
from app.domain.test_sessions import assessment_service

router = APIRouter(prefix="/test", tags=["test"])


@router.post('/start', response_model=TestStartResponse)
def start_test(
    config: TestSessionCreate,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Start a new test session and return questions. Charged only once the session exists."""
    return test_sessions.start_test(config, current_user, db)


@router.post('/{session_id}/answer', response_model=IELTSAssessmentResult)
async def submit_test_answer(
    session_id: str,
    audio_file: UploadFile = File(...),
    question_id: str = Form(...),
    question_text: str = Form(...),
    part_number: int = Form(1, ge=1, le=3),
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
    idempotency_key: str | None = Header(None, alias="Idempotency-Key"),
):
    """Submit an answer for a test question and get assessment."""
    return await test_sessions.submit_test_answer(session_id, audio_file, question_id, question_text, part_number, current_user, db, idempotency_key)


@router.post('/{session_id}/complete', response_model=TestSessionSchema)
def complete_test(
    session_id: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Mark a test session as complete and calculate scores."""
    return test_sessions.complete_test(session_id, current_user, db)


@router.get('/{session_id}/report')
def get_test_report(
    session_id: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Get the detailed report for a test session."""
    return test_sessions.get_test_report(session_id, current_user, db)


@router.get('/history', response_model=List[TestSessionSchema])
def get_test_history(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Get the user's test history. Guests have no stored history."""
    return test_sessions.get_test_history(current_user, db)


@router.get('/exam-sets', response_model=List[ExamSetSchema])
def get_exam_sets(
    db: DbSession = Depends(get_db),
):
    """Get all available pre-built exam sets."""
    return test_sessions.get_exam_sets(db)
