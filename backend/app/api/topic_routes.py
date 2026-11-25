"""HTTP routes for topic."""
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import topics
from app.domain.contracts import Topic as TopicSchema, Question as QuestionSchema

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get('', response_model=List[TopicSchema])
def get_topics(
    part: Optional[int] = Query(None, description='Filter topics by IELTS Part (1, 2, or 3)'),
    db: DbSession = Depends(get_db),
):
    """Get all topics, optionally filtered by part."""
    return topics.get_topics(part, db)


@router.get('/{topic_id}/questions', response_model=List[QuestionSchema])
def get_topic_questions(
    topic_id: str,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Get all questions for a specific topic."""
    return topics.get_topic_questions(topic_id, current_user, db)
