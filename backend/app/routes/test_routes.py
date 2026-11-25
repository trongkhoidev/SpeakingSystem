"""Test exam routes."""

from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.assessment import IELTSAssessmentResult
from app.models.schemas import ExamSet as ExamSetSchema, TestSession as TestSessionSchema, TestSessionCreate, TestStartResponse
from app.models.sqlalchemy_models import ExamSet, TestSession, User
from app.routes.auth_routes import get_current_user
from app.services.assessment_service import AssessmentService
from app.services.blob_service import BlobService
from app.services.test_service import TestService
from app.services.token_service import TokenService
from app.services.trial_service import TrialService
from app.utils.guards import is_guest, principal_id, read_audio_upload

router = APIRouter(prefix="/test", tags=["test"])
assessment_service = AssessmentService()
blob_service = BlobService()


def _owns_session(session: TestSession, current_user) -> bool:
    if is_guest(current_user):
        return session.user_id is None and session.guest_id == current_user["id"]
    return session.user_id == current_user.id


def _load_owned_session(db: Session, session_id: str, current_user) -> TestSession:
    session = db.query(TestSession).filter(TestSession.id == session_id).first()
    # Missing and not-yours get the same 404, so session ids cannot be probed.
    if not session or not _owns_session(session, current_user):
        raise HTTPException(status_code=404, detail="Test session not found")
    return session


@router.post("/start", response_model=TestStartResponse)
def start_test(
    config: TestSessionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Start a new test session and return questions. Charged only once the session exists."""
    if is_guest(current_user):
        trial_key = current_user["fingerprint"]
        if not TrialService.can_test(db, trial_key):
            raise HTTPException(
                status_code=403,
                detail="Guest trial quota reached. Please sign in with Google to continue."
            )
        cost = None
    try:
        hold = None if is_guest(current_user) else TokenService.reserve(db, current_user, ref_type="test_start")
        session = TestService.create_session(
            db,
            config,
            user_id=None if is_guest(current_user) else current_user.id,
            guest_id=current_user["id"] if is_guest(current_user) else None,
        )
        questions = TestService.get_test_questions(db, config=config)

        if is_guest(current_user):
            TrialService.increment_test(db, trial_key)
        else:
            TokenService.commit_reservation(db, current_user, hold.id, ref_id=session.id)
            db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "session": session,
        "questions": questions
    }


@router.post("/{session_id}/answer", response_model=IELTSAssessmentResult)
async def submit_test_answer(
    session_id: str,
    audio_file: UploadFile = File(...),
    question_id: str = Form(...),
    question_text: str = Form(...),
    part_number: int = Form(1),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Submit an answer for a test question and get assessment."""
    session = _load_owned_session(db, session_id, current_user)
    if session.completed_at:
        raise HTTPException(status_code=400, detail="This test has already been completed.")

    audio = await read_audio_upload(audio_file)
    return await assessment_service.run_assessment_pipeline(
        audio_data=audio,
        audio_filename=audio_file.filename or "audio.webm",
        question_text=question_text,
        user_id=principal_id(current_user),
        question_id=question_id,
        session_id=session_id,
        db=db
    )


@router.post("/{session_id}/complete", response_model=TestSessionSchema)
def complete_test(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Mark a test session as complete and calculate scores."""
    _load_owned_session(db, session_id, current_user)  # check ownership before any write
    session = TestService.complete_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Test session not found")
    return session


@router.get("/{session_id}/report")
def get_test_report(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get the detailed report for a test session."""
    _load_owned_session(db, session_id, current_user)
    report = TestService.get_session_report(db, session_id, blob_service=blob_service)
    if not report:
        raise HTTPException(status_code=404, detail="Report not available")
    return report


@router.get("/history", response_model=List[TestSessionSchema])
def get_test_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get the user's test history. Guests have no stored history."""
    if is_guest(current_user):
        return []
    return TestService.get_user_test_history(db, current_user.id)


@router.get("/exam-sets", response_model=List[ExamSetSchema])
async def get_exam_sets(
    db: Session = Depends(get_db)
):
    """Get all available pre-built exam sets."""
    return db.query(ExamSet).filter(ExamSet.is_active == True).all()  # noqa: E712
