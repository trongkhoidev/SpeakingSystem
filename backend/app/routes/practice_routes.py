import json
import logging
import uuid
from typing import List

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..core.database import get_db
from ..models.schemas import TopicWithQuestions
from ..models.sqlalchemy_models import CustomQuestion, PracticeAnswer, PracticeSession, Topic, User
from ..routes.auth_routes import get_current_user
from ..utils.guards import is_guest, principal_id

router = APIRouter(prefix="/practice", tags=["practice"])
logger = logging.getLogger(__name__)


class QuestionInput(BaseModel):
    text: str = Field(max_length=2000)
    part: int = Field(ge=1, le=3)


class SessionCreateRequest(BaseModel):
    title: str = Field(max_length=200)
    questions: List[QuestionInput] = Field(max_length=50)


@router.post("/session")
async def create_practice_session(
    data: SessionCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_id = principal_id(current_user)

    if is_guest(current_user):
        # Guest practice sessions are not stored; the frontend gets a transient session.
        return {
            "id": f"guest-session-{uuid.uuid4()}",
            "title": data.title,
            "questions": [
                {"id": str(uuid.uuid4()), "question_text": q.text, "part": q.part}
                for q in data.questions
            ]
        }

    session = PracticeSession(
        id=str(uuid.uuid4()),
        user_id=user_id,
        title=data.title
    )
    db.add(session)

    saved_questions = []
    for q_in in data.questions:
        q = CustomQuestion(
            id=str(uuid.uuid4()),
            user_id=user_id,
            session_id=session.id,
            question_text=q_in.text,
            part=q_in.part
        )
        db.add(q)
        saved_questions.append(q)

    try:
        db.commit()
    except Exception:
        db.rollback()
        logger.error("Failed to save practice session", exc_info=True)
        raise HTTPException(status_code=500, detail="Could not save the practice session. Please try again.")

    db.refresh(session)
    return {
        "id": session.id,
        "title": session.title,
        "questions": [
            {"id": q.id, "question_text": q.question_text, "part": q.part}
            for q in saved_questions
        ]
    }


@router.get("/sessions")
async def get_user_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_id = principal_id(current_user)
    sessions = db.query(PracticeSession).filter(
        PracticeSession.user_id == user_id
    ).order_by(PracticeSession.started_at.desc()).all()

    result = []
    for s in sessions:
        q_count = db.query(CustomQuestion).filter(CustomQuestion.session_id == s.id).count()
        answers = db.query(PracticeAnswer).join(CustomQuestion).filter(CustomQuestion.session_id == s.id).all()
        bands = [float(a.overall_band) for a in answers if a.overall_band is not None]
        result.append({
            "id": s.id,
            "title": s.title,
            "started_at": s.started_at,
            "question_count": q_count,
            "answer_count": len(answers),
            "avg_band": sum(bands) / len(bands) if bands else 0,
        })

    return result


@router.get("/sessions/{session_id}/questions")
async def get_session_questions(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_id = principal_id(current_user)
    questions = db.query(CustomQuestion).filter(
        CustomQuestion.session_id == session_id,
        CustomQuestion.user_id == user_id
    ).all()

    result = []
    for q in questions:
        answer = db.query(PracticeAnswer).filter(
            PracticeAnswer.custom_question_id == q.id
        ).first()

        feedback = None
        if answer and answer.llm_result:
            try:
                feedback = json.loads(answer.llm_result)
            except (ValueError, TypeError):
                logger.warning(f"Stored feedback for answer {answer.id} is not valid JSON")

        result.append({
            "id": q.id,
            "question_text": q.question_text,
            "part": q.part,
            "status": "answered" if answer else "pending",
            "feedback": feedback,
            "overall_band": answer.overall_band if answer else None
        })

    return result


@router.delete("/sessions/{session_id}")
async def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    user_id = principal_id(current_user)
    session = db.query(PracticeSession).filter(
        PracticeSession.id == session_id,
        PracticeSession.user_id == user_id
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    db.delete(session)
    db.commit()
    return {"message": "Session deleted"}


@router.get("/topics", response_model=List[TopicWithQuestions])
async def get_curated_topics(
    db: Session = Depends(get_db)
):
    """Get all curated topics with their questions for the suggestion panel."""
    return db.query(Topic).order_by(Topic.order_index).all()
