"""HTTP routes for question."""
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from app.api.deps import DbSession, Principal, get_current_user, get_db
from app.domain import questions
from app.domain.contracts import (
    Question as QuestionSchema,
    CustomQuestionBase,
    CustomQuestion as CustomQuestionSchema,
)

router = APIRouter(prefix="/questions", tags=["questions"])


@router.get('', response_model=List[QuestionSchema])
def get_questions_by_part(
    part: Optional[int] = Query(None, description='Filter by IELTS Part (1, 2, or 3)'),
    db: DbSession = Depends(get_db),
):
    """Fetch questions by part number."""
    return questions.get_questions_by_part(part, db)


@router.post('/custom', response_model=CustomQuestionSchema)
def create_custom_question(
    question_data: CustomQuestionBase,
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Create a new custom question for the current user."""
    return questions.create_custom_question(question_data, current_user, db)


@router.get('/custom', response_model=List[CustomQuestionSchema])
def get_custom_questions(
    current_user: Principal = Depends(get_current_user),
    db: DbSession = Depends(get_db),
):
    """Get all custom questions created by the current user."""
    return questions.get_custom_questions(current_user, db)
