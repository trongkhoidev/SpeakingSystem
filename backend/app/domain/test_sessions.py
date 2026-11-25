"""Test exam routes."""
from app.infra.db.repositories import select_rows


from fastapi import HTTPException
from sqlalchemy.orm import Session



from app.infra.db.models import ExamSet, TestSession
from app.domain.assessment import AssessmentService
from app.integrations.storage import BlobService
from app.domain.mock_exam import TestService
from app.domain.wallet import TokenService
from app.domain.guest_trial import TrialService
from app.domain.guards import is_guest
from app.domain.ownership import require_owner
from app.domain.submissions import submit_recording
from app.infra.db.repositories.assessments import test_session

assessment_service = AssessmentService()

blob_service = BlobService()

def _load_owned_session(db, session_id, current_user, *, lock=False):
    return require_owner(test_session(db, session_id, lock=lock), current_user, detail="Test session not found")


def start_test(config, current_user, db):
    """Start a new test session and return questions. Charged only once the session exists."""
    if is_guest(current_user):
        trial_key = current_user["fingerprint"]
        if not TrialService.can_test(db, trial_key, commit=False, principal=current_user["id"]):
            raise HTTPException(
                status_code=403,
                detail="Guest trial quota reached. Please sign in with Google to continue."
            )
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

async def submit_test_answer(session_id, audio_file, question_id, question_text, part_number, current_user, db, idempotency_key=None):
    return await submit_recording(
        assessment_service, db, current_user, audio_file, question_id, question_text, idempotency_key,
        session_id=session_id, part=part_number,
    )


def complete_test(session_id, current_user, db):
    """Mark a test session as complete and calculate scores."""
    _load_owned_session(db, session_id, current_user, lock=True)
    session = TestService.complete_session(db, session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Test session not found")
    return session

def get_test_report(session_id, current_user, db):
    """Get the detailed report for a test session."""
    _load_owned_session(db, session_id, current_user)
    report = TestService.get_session_report(db, session_id, blob_service=blob_service)
    if not report:
        raise HTTPException(status_code=404, detail="Report not available")
    return report

def get_test_history(current_user, db):
    """Get the user's test history. Guests have no stored history."""
    if is_guest(current_user):
        return []
    return TestService.get_user_test_history(db, current_user.id)

def get_exam_sets(db):
    """Get all available pre-built exam sets."""
    return select_rows(db, ExamSet).filter(ExamSet.is_active == True).all()  # noqa: E712
