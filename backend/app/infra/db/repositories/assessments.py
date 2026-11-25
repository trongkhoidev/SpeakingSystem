"""Repositories for submission claims, answer replay and operational telemetry."""
from datetime import timedelta, datetime, timezone
from decimal import Decimal

from sqlalchemy import func

from app.infra.db.models import (
    AssessmentAudit, AssessmentSubmission, CustomQuestion, PracticeAnswer, PracticeSession, Question, TestAnswer, TestSession,
)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def claim_row(db, key):
    return db.query(AssessmentSubmission).with_hint(
        AssessmentSubmission, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql",
    ).filter_by(key=key).populate_existing().first()


def test_session(db, session_id, *, lock=False):
    query = db.query(TestSession).filter_by(id=session_id).populate_existing()
    if lock:
        query = query.with_hint(TestSession, "WITH (UPDLOCK, HOLDLOCK)", dialect_name="mssql")
    return query.first()


def practice_session(db, session_id):
    return db.get(PracticeSession, session_id)


def custom_question(db, question_id):
    return db.get(CustomQuestion, question_id)


def question(db, question_id):
    return db.get(Question, question_id)


def answer(db, answer_id, *, test=False):
    return db.get(TestAnswer if test else PracticeAnswer, answer_id)


def practice_average(db, user_id):
    # Keep the aggregate on the owning user's indexed rows while other users commit.
    return db.query(func.avg(PracticeAnswer.overall_band)).join(PracticeSession).with_hint(
        PracticeSession, "WITH (FORCESEEK(ix_practice_sessions_user_id (user_id)))", dialect_name="mssql",
    ).with_hint(
        PracticeAnswer, "WITH (FORCESEEK(ix_practice_answers_session_id (session_id)))", dialect_name="mssql",
    ).filter(PracticeSession.user_id == user_id).scalar()


def pending_audio(db, limit):
    # Return ids only, then load one audio payload at a time.
    rows = []
    for model in (PracticeAnswer, TestAnswer):
        rows.extend((model is TestAnswer, row[0]) for row in db.query(model.id).filter(
            model.audio_status == "pending", model.audio_pending_data.isnot(None),
        ).order_by(model.created_at).limit(limit).all())
    return rows


def daily_cost(db, day=None):
    start = day or utc_now().replace(hour=0, minute=0, second=0, microsecond=0)
    return db.query(func.sum(AssessmentAudit.cost_usd)).filter(
        AssessmentAudit.created_at >= start, AssessmentAudit.created_at < start + timedelta(days=1),
    ).scalar() or Decimal(0)


def audit_by_request(db, correlation):
    return db.query(AssessmentAudit).filter_by(request_id=correlation).order_by(AssessmentAudit.created_at).all()



def pending_guest_practices(db, guest_id):
    return db.query(AssessmentSubmission).filter(
        AssessmentSubmission.principal == guest_id, AssessmentSubmission.scope == "practice",
        AssessmentSubmission.result_json.is_(None), AssessmentSubmission.expires_at > utc_now(),
    ).count()
