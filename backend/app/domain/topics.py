"""Topic routes."""
from app.infra.db.repositories import select_rows




from app.infra.db.models import Topic, Question


def get_topics(part, db):
    """Get all topics, optionally filtered by part."""
    query = select_rows(db, Topic)
    if part is not None and part > 0:
        query = query.filter(Topic.part == part)

    return query.order_by(Topic.order_index).all()

def get_topic_questions(topic_id, current_user, db):
    """Get all questions for a specific topic."""
    questions = select_rows(db, Question).filter(
        Question.topic_id == topic_id
    ).order_by(Question.order_index).all()

    return questions
