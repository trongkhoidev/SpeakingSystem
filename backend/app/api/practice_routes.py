"""HTTP routes for practice."""
from typing import List
from fastapi import APIRouter, Depends
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import practice
from app.domain.contracts import TopicWithQuestions
from app.domain.practice import SessionCreateRequest

router = APIRouter(prefix="/practice", tags=["practice"])


@router.post('/session')
def create_practice_session(
    data: SessionCreateRequest,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return practice.create_practice_session(data, current_user, db)


@router.get('/sessions')
def get_user_sessions(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return practice.get_user_sessions(current_user, db)


@router.get('/sessions/{session_id}/questions')
def get_session_questions(
    session_id: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return practice.get_session_questions(session_id, current_user, db)


@router.delete('/sessions/{session_id}')
def delete_session(
    session_id: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    return practice.delete_session(session_id, current_user, db)


@router.get('/topics', response_model=List[TopicWithQuestions])
def get_curated_topics(
    db: DbSession = Depends(get_db),
):
    """Get all curated topics with their questions for the suggestion panel."""
    return practice.get_curated_topics(db)
