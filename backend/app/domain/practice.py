import json
from app.infra.db.repositories import select_rows
import logging
import uuid
from typing import List
from fastapi import HTTPException
from pydantic import BaseModel, Field



from app.infra.db.models import CustomQuestion, PracticeAnswer, PracticeSession, Topic
from app.domain.guards import is_guest, principal_id
from app.domain.ownership import require_owner
from app.infra.db.repositories.assessments import practice_session
from app.integrations.storage import BlobService

logger = logging.getLogger(__name__)

class QuestionInput(BaseModel):
    text: str = Field(max_length=2000)
    part: int = Field(ge=1, le=3)

class SessionCreateRequest(BaseModel):
    title: str = Field(max_length=200)
    questions: List[QuestionInput] = Field(max_length=50)

def create_practice_session(data, current_user, db):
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

def get_user_sessions(current_user, db):
    user_id = principal_id(current_user)
    sessions = select_rows(db, PracticeSession).filter(
        PracticeSession.user_id == user_id
    ).order_by(PracticeSession.started_at.desc()).all()

    result = []
    for s in sessions:
        q_count = select_rows(db, CustomQuestion).filter(CustomQuestion.session_id == s.id).count()
        answers = select_rows(db, PracticeAnswer).join(CustomQuestion).filter(CustomQuestion.session_id == s.id).all()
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

def _saved_assessment(answer, question, feedback):
    if not answer:
        return None

    def decode(value, default):
        if not value:
            return default
        try:
            return json.loads(value) or default
        except (ValueError, TypeError):
            return default

    def score(value):
        return float(value) if value is not None else None

    metrics = {
        name: score(getattr(answer, name))
        for name in ("accuracy_score", "fluency_score", "completeness_score", "prosody_score")
    }
    audio_url = None
    if answer.audio_blob_url and answer.audio_status not in {"pending", "failed"}:
        audio_url = BlobService().get_signed_url(answer.audio_blob_url)

    return {
        "id": answer.id, "question_id": question.id, "user_id": question.user_id,
        "student_transcript": answer.student_transcript or "",
        "band_scores": {"FC": score(answer.fc_band), "LR": score(answer.lr_band),
                        "GRA": score(answer.gra_band), "PRON": score(answer.pronunciation_band)},
        "overall_band": score(answer.overall_band),
        "color_coded_transcript": decode(answer.word_details, []),
        "feedback_json": feedback or {},
        "azure_pronunciation": metrics,
        "speech_evidence": decode(answer.speech_evidence, None),
        "audio_url": audio_url, "audio_status": answer.audio_status,
        "request_id": answer.request_id,
    }


def get_session_questions(session_id, current_user, db):
    user_id = principal_id(current_user)
    require_owner(practice_session(db, session_id), current_user, detail="Session not found")
    questions = select_rows(db, CustomQuestion).filter(
        CustomQuestion.session_id == session_id,
        CustomQuestion.user_id == user_id
    ).all()

    result = []
    for q in questions:
        answer = select_rows(db, PracticeAnswer).filter(
            PracticeAnswer.custom_question_id == q.id
        ).order_by(PracticeAnswer.created_at.desc(), PracticeAnswer.id.desc()).first()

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
            "assessment": _saved_assessment(answer, q, feedback),
            "overall_band": answer.overall_band if answer else None
        })

    return result

def delete_session(session_id, current_user, db):
    session = require_owner(practice_session(db, session_id), current_user, detail="Session not found")
    db.delete(session)
    db.commit()
    return {"message": "Session deleted"}

def get_curated_topics(db):
    """Get all curated topics with their questions for the suggestion panel."""
    return select_rows(db, Topic).order_by(Topic.order_index).all()
