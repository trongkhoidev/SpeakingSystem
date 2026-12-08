"""baseline

Idempotent baseline: safe on a fresh database and on the existing production
database that was previously managed by migrate_db.py / fix_db.py.

* Creates any missing table using a FROZEN copy of the pre-Alembic schema
  (it still has azure_result / completeness_score; revision 0002 changes those).
* Adds every column formerly added by migrate_db.py / fix_db.py only if missing.

Revision ID: 0001
Revises:
"""
import uuid

import sqlalchemy as sa
from alembic import op
from sqlalchemy import DECIMAL, Boolean, Column, Date, Float, ForeignKey, Integer, String
from sqlalchemy.dialects import mssql
from sqlalchemy.dialects.mssql import NVARCHAR as MSSQL_NVARCHAR
from sqlalchemy.orm import DeclarativeBase, relationship
from sqlalchemy.sql import func

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

# ---------------------------------------------------------------------------
# Frozen pre-Alembic schema (copy of the old ORM models). Do not edit.
# ---------------------------------------------------------------------------




class Base(DeclarativeBase):
    """Private metadata so this baseline never changes when app models do."""


# Map to NVARCHAR(MAX) for SQL Server
NVARCHAR_MAX = MSSQL_NVARCHAR(None)


class User(Base):
    """User profile table.
    
    Design: UUID PK, Google OAuth fields, streak/band tracking.
    Implementation note: Using Google Sub ID as PK (String) for simplicity,
    since it's the primary identifier from Google OAuth.
    """
    __tablename__ = "users"
    
    id = Column(String(255), primary_key=True, index=True)  # Google Sub ID
    email = Column(MSSQL_NVARCHAR(100), unique=True, index=True, nullable=False)
    full_name = Column(MSSQL_NVARCHAR(200))
    google_id = Column(MSSQL_NVARCHAR(500), nullable=True)
    avatar_url = Column(MSSQL_NVARCHAR(500))
    day_streak = Column(Integer, default=0)
    last_practice_date = Column(Date, nullable=True)
    estimated_band = Column(DECIMAL(3, 1), default=0.0)
    streak_calendar = Column(NVARCHAR_MAX, nullable=True)  # JSON string
    role = Column(MSSQL_NVARCHAR(20), default="user")  # admin, user
    status = Column(MSSQL_NVARCHAR(20), default="active")  # active, suspended
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    
    # Relationships
    wallet = relationship("UserTokenWallet", back_populates="user", uselist=False)
    practice_sessions = relationship("PracticeSession", back_populates="user")
    test_sessions = relationship("TestSession", back_populates="user")
    custom_questions = relationship("CustomQuestion", back_populates="user")
    feedbacks = relationship("UserFeedback", back_populates="user")


class Topic(Base):
    """IELTS topic table."""
    __tablename__ = "topics"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(MSSQL_NVARCHAR(200), nullable=False)
    part = Column(Integer, nullable=False)  # 1, 2, or 3
    description = Column(NVARCHAR_MAX, nullable=True)
    order_index = Column(Integer, nullable=True)
    
    questions = relationship("Question", back_populates="topic")


class Question(Base):
    """IELTS question bank table."""
    __tablename__ = "questions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    topic_id = Column(String(36), ForeignKey("topics.id"), nullable=True)
    part = Column(Integer, nullable=False)  # 1, 2, or 3
    question_text = Column(NVARCHAR_MAX, nullable=False)
    model_answer = Column(NVARCHAR_MAX, nullable=True)
    cue_card_json = Column(NVARCHAR_MAX, nullable=True)  # Part 2 only - JSON
    order_index = Column(Integer, nullable=True)
    cefr_level = Column(MSSQL_NVARCHAR(10), nullable=True)
    linked_part2_id = Column(String(36), ForeignKey("questions.id"), nullable=True)
    
    topic = relationship("Topic", back_populates="questions")
    practice_answers = relationship("PracticeAnswer", back_populates="question")
    test_answers = relationship("TestAnswer", back_populates="question")


class CustomQuestion(Base):
    """User-created custom questions."""
    __tablename__ = "custom_questions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), ForeignKey("users.id"), nullable=True)  # Nullable for guests
    part = Column(Integer, nullable=False)  # 1, 2, or 3
    question_text = Column(NVARCHAR_MAX, nullable=False)
    session_id = Column(String(36), ForeignKey("practice_sessions.id"), nullable=True)
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    
    user = relationship("User", back_populates="custom_questions")
    session = relationship("PracticeSession", back_populates="custom_questions")
    practice_answers = relationship("PracticeAnswer", back_populates="custom_question", cascade="all, delete-orphan")


class PracticeSession(Base):
    """Groups related practice answers."""
    __tablename__ = "practice_sessions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), ForeignKey("users.id"), nullable=True)  # Nullable for guests
    title = Column(NVARCHAR_MAX, nullable=True)
    topic_id = Column(String(36), ForeignKey("topics.id"), nullable=True)
    part = Column(Integer, nullable=True)
    started_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    completed_at = Column(MSSQL_NVARCHAR(50), nullable=True)
    
    user = relationship("User", back_populates="practice_sessions")
    answers = relationship("PracticeAnswer", back_populates="session", cascade="all, delete-orphan")
    custom_questions = relationship("CustomQuestion", back_populates="session", cascade="all, delete-orphan")


class PracticeAnswer(Base):
    """Individual practice answer with full scoring data."""
    __tablename__ = "practice_answers"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    session_id = Column(String(36), ForeignKey("practice_sessions.id"), nullable=True)
    question_id = Column(String(36), ForeignKey("questions.id"), nullable=True)
    custom_question_id = Column(String(36), ForeignKey("custom_questions.id"), nullable=True)
    
    student_transcript = Column(NVARCHAR_MAX, nullable=True)
    audio_blob_url = Column(MSSQL_NVARCHAR(500), nullable=True)
    duration_seconds = Column(Float, nullable=True)
    
    # Raw AI results (stored as JSON text)
    azure_result = Column(NVARCHAR_MAX, nullable=True)  # JSON
    llm_result = Column(NVARCHAR_MAX, nullable=True)  # JSON
    
    # Azure sub-scores (0-100)
    accuracy_score = Column(DECIMAL(5, 1), nullable=True)
    fluency_score = Column(DECIMAL(5, 1), nullable=True)
    completeness_score = Column(DECIMAL(5, 1), nullable=True)
    prosody_score = Column(DECIMAL(5, 1), nullable=True)
    
    # IELTS Band scores (0-9)
    fc_band = Column(DECIMAL(3, 1), nullable=True)
    lr_band = Column(DECIMAL(3, 1), nullable=True)
    gra_band = Column(DECIMAL(3, 1), nullable=True)
    pronunciation_band = Column(DECIMAL(3, 1), nullable=True)
    overall_band = Column(DECIMAL(3, 1), nullable=True)
    
    # Word-level details (JSON)
    word_details = Column(NVARCHAR_MAX, nullable=True)
    
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    
    session = relationship("PracticeSession", back_populates="answers")
    question = relationship("Question", back_populates="practice_answers")
    custom_question = relationship("CustomQuestion", back_populates="practice_answers")


class TestSession(Base):
    """IELTS test exam session."""
    __tablename__ = "test_sessions"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), ForeignKey("users.id"), nullable=True)  # Nullable for guests
    exam_set_id = Column(String(36), ForeignKey("exam_sets.id"), nullable=True)
    examiner_voice = Column(MSSQL_NVARCHAR(100), nullable=True)
    question_count = Column(Integer, nullable=True)
    follow_up_enabled = Column(Boolean, default=False)
    parts_included = Column(Integer, nullable=True)  # Bitmask or comma-separated
    overall_band = Column(DECIMAL(3, 1), nullable=True)
    part_scores = Column(NVARCHAR_MAX, nullable=True)  # JSON
    overall_feedback = Column(NVARCHAR_MAX, nullable=True)
    started_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    completed_at = Column(MSSQL_NVARCHAR(50), nullable=True)
    
    user = relationship("User", back_populates="test_sessions")
    exam_set = relationship("ExamSet", back_populates="test_sessions")
    answers = relationship("TestAnswer", back_populates="test_session")


class TestAnswer(Base):
    """Individual test answer."""
    __tablename__ = "test_answers"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    test_session_id = Column(String(36), ForeignKey("test_sessions.id"), nullable=False)
    question_id = Column(String(36), ForeignKey("questions.id"), nullable=False)
    part_number = Column(Integer, nullable=True)
    
    student_transcript = Column(NVARCHAR_MAX, nullable=True)
    audio_blob_url = Column(MSSQL_NVARCHAR(500), nullable=True)
    
    # Raw AI results (JSON)
    azure_result = Column(NVARCHAR_MAX, nullable=True)
    llm_result = Column(NVARCHAR_MAX, nullable=True)
    
    # Azure sub-scores (0-100)
    accuracy_score = Column(DECIMAL(5, 1), nullable=True)
    fluency_score = Column(DECIMAL(5, 1), nullable=True)
    completeness_score = Column(DECIMAL(5, 1), nullable=True)
    prosody_score = Column(DECIMAL(5, 1), nullable=True)
    
    # IELTS Band scores (0-9)
    fc_band = Column(DECIMAL(3, 1), nullable=True)
    lr_band = Column(DECIMAL(3, 1), nullable=True)
    gra_band = Column(DECIMAL(3, 1), nullable=True)
    pronunciation_band = Column(DECIMAL(3, 1), nullable=True)
    overall_band = Column(DECIMAL(3, 1), nullable=True)
    
    # Word-level details (JSON)
    word_details = Column(NVARCHAR_MAX, nullable=True)
    
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    
    test_session = relationship("TestSession", back_populates="answers")
    question = relationship("Question", back_populates="test_answers")


class UserFeedback(Base):
    """User satisfaction ratings and comments."""
    __tablename__ = "user_feedbacks"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), ForeignKey("users.id"), nullable=True)
    rating = Column(Integer, nullable=False)  # 1-5
    comment = Column(NVARCHAR_MAX, nullable=True)
    category = Column(MSSQL_NVARCHAR(50), nullable=True)  # General, AI Accuracy, UI
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    
    user = relationship("User")


class GuestTrial(Base):
    """Tracks trial usage for non-logged-in users."""
    __tablename__ = "guest_trials"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    guest_id = Column(String(100), unique=True, index=True)  # Device fingerprint
    practice_count = Column(Integer, default=0)
    test_count = Column(Integer, default=0)
    user_agent = Column(MSSQL_NVARCHAR(500), nullable=True)
    last_ip = Column(MSSQL_NVARCHAR(50), nullable=True)
    converted_user_id = Column(String(255), nullable=True) # ID of registered user if they convert
    last_active = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())


class UserTokenWallet(Base):
    """Tracks token usage and plan for each registered user."""
    __tablename__ = "user_token_wallets"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), ForeignKey("users.id"), unique=True, index=True, nullable=False)
    user = relationship("User", back_populates="wallet")
    plan_code = Column(MSSQL_NVARCHAR(20), default="free")
    token_balance = Column(Integer, default=0)
    monthly_token_used = Column(Integer, default=0)
    lifetime_token_used = Column(Integer, default=0)
    monthly_token_limit = Column(Integer, default=200)
    last_token_reset_at = Column(MSSQL_NVARCHAR(50), nullable=True)
    daily_trial_claimed_at = Column(MSSQL_NVARCHAR(50), nullable=True)
    facebook_rewarded = Column(Boolean, default=False)
    x_rewarded = Column(Boolean, default=False)
    expires_at = Column(MSSQL_NVARCHAR(50), nullable=True) # ISO format date
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())


class BillingPlan(Base):
    """Persisted billing plan config editable by admin."""
    __tablename__ = "billing_plans"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    code = Column(MSSQL_NVARCHAR(20), unique=True, index=True, nullable=False)
    name = Column(MSSQL_NVARCHAR(100), nullable=False)
    monthly_tokens = Column(Integer, nullable=False, default=200)
    practice_cost = Column(Integer, nullable=False, default=10)
    test_start_cost = Column(Integer, nullable=False, default=35)
    daily_trial_bonus = Column(Integer, nullable=False, default=15)
    price_vnd = Column(Integer, nullable=False, default=0) # Base 1 month price
    price_3m = Column(Integer, nullable=True) # Optional fixed price for 3m
    price_6m = Column(Integer, nullable=True) # Optional fixed price for 6m
    price_12m = Column(Integer, nullable=True) # Optional fixed price for 12m
    bank_account_info = Column(NVARCHAR_MAX, nullable=True) # e.g. "Vietcombank - 123456789 - NGUYEN VAN A"
    updated_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())


class SubscriptionRequest(Base):
    """User transfer request waiting for admin confirmation."""
    __tablename__ = "subscription_requests"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(255), ForeignKey("users.id"), nullable=False, index=True)
    plan_code = Column(MSSQL_NVARCHAR(20), nullable=False)
    amount_vnd = Column(Integer, nullable=False)
    transfer_ref = Column(MSSQL_NVARCHAR(200), nullable=True)
    duration_months = Column(Integer, default=1)
    note = Column(NVARCHAR_MAX, nullable=True)
    status = Column(MSSQL_NVARCHAR(20), default="pending", index=True)  # pending/approved/rejected
    reviewed_by = Column(String(255), ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(MSSQL_NVARCHAR(50), nullable=True)
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())


class ExamSet(Base):
    __tablename__ = "exam_sets"
    
    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name = Column(MSSQL_NVARCHAR(200), nullable=False)
    description = Column(NVARCHAR_MAX, nullable=True)
    question_ids_json = Column(NVARCHAR_MAX, nullable=False)  # JSON string of question IDs
    estimated_minutes = Column(Integer, default=14)
    difficulty = Column(MSSQL_NVARCHAR(20), default="medium")
    is_active = Column(Boolean, default=True)
    tag = Column(MSSQL_NVARCHAR(100), nullable=True)  # e.g. "Forecast Q2/2026"
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())
    
    test_sessions = relationship("TestSession", back_populates="exam_set")


class TokenAllocation(Base):
    """Audit log for manual token allocations by admin."""
    __tablename__ = "token_allocations"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    admin_id = Column(String(255), ForeignKey("users.id"), nullable=False)
    user_id = Column(String(255), ForeignKey("users.id"), nullable=False)
    amount = Column(Integer, nullable=False)
    reason = Column(NVARCHAR_MAX, nullable=True)
    created_at = Column(MSSQL_NVARCHAR(50), server_default=func.now())

    admin = relationship("User", foreign_keys=[admin_id])
    recipient = relationship("User", foreign_keys=[user_id])


# (table, column, type, extra kwargs) additions that used to live in migrate_db.py and fix_db.py.
_NV_MAX = mssql.NVARCHAR(None)
_MISSING_COLUMNS = [
    ("user_token_wallets", "expires_at", mssql.NVARCHAR(50), {}),
    ("billing_plans", "price_3m", sa.Integer(), {}),
    ("billing_plans", "price_6m", sa.Integer(), {}),
    ("billing_plans", "price_12m", sa.Integer(), {}),
    ("billing_plans", "bank_account_info", _NV_MAX, {}),
    ("subscription_requests", "duration_months", sa.Integer(), {"server_default": "1"}),
    ("users", "day_streak", sa.Integer(), {"server_default": "0"}),
    ("users", "last_practice_date", sa.Date(), {}),
    ("users", "estimated_band", sa.DECIMAL(3, 1), {"server_default": "0.0"}),
    ("users", "streak_calendar", _NV_MAX, {}),
    ("test_sessions", "exam_set_id", sa.String(36), {}),
    ("test_sessions", "overall_feedback", _NV_MAX, {}),
    ("guest_trials", "user_agent", mssql.NVARCHAR(500), {}),
    ("guest_trials", "last_ip", mssql.NVARCHAR(50), {}),
    ("guest_trials", "converted_user_id", sa.String(255), {}),
]


def upgrade() -> None:
    bind = op.get_bind()

    # 1. Missing tables (existing ones are left untouched).
    Base.metadata.create_all(bind=bind, checkfirst=True)

    # 2. Missing columns on tables that pre-date them.
    inspector = sa.inspect(bind)
    for table, name, type_, kwargs in _MISSING_COLUMNS:
        existing = {c["name"] for c in inspector.get_columns(table)}
        if name not in existing:
            op.add_column(table, sa.Column(name, type_, nullable=True, **kwargs))


def downgrade() -> None:
    # The baseline is the starting point; downgrading below it would destroy all data.
    raise NotImplementedError("Cannot downgrade below the baseline revision")
