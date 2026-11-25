"""Question routes — custom questions + questions by part."""
from app.infra.db.repositories import select_rows




import uuid
from app.infra.db.models import Question, CustomQuestion
from app.domain.guards import principal_id, require_registered_user


def get_questions_by_part(part, db):
    """Fetch questions by part number."""
    query = select_rows(db, Question)
    if part is not None:
        query = query.filter(Question.part == part)
    return query.order_by(Question.order_index).all()

def create_custom_question(question_data, current_user, db):
    """Create a new custom question for the current user."""
    require_registered_user(current_user)  # guests have no users row for the foreign key
    new_question = CustomQuestion(
        id=str(uuid.uuid4()),
        question_text=question_data.question_text,
        part=question_data.part,
        user_id=current_user.id
    )

    db.add(new_question)
    db.commit()
    db.refresh(new_question)

    return new_question

def get_custom_questions(current_user, db):
    """Get all custom questions created by the current user."""
    questions = select_rows(db, CustomQuestion).filter(
        CustomQuestion.user_id == principal_id(current_user)
    ).all()

    return questions
