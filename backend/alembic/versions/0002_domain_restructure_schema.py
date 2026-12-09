"""schema additions introduced with the domain/infra restructure

Brings a database at the 0001 baseline up to the current ORM models:
new tables (token ledger, audit, idempotent submissions) and new columns.
Check constraints, indexes and triggers are still reconciled at startup by
migrate_db.py. azure_result / completeness_score are intentionally kept: the
application still dual-writes azure_result alongside speech_evidence.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_EVIDENCE_COLUMNS = (
    ("idempotency_key", "VARCHAR(64) NULL"), ("request_id", "VARCHAR(100) NULL"),
    ("provider", "VARCHAR(40) NULL"), ("model", "VARCHAR(100) NULL"),
    ("speech_evidence", "NVARCHAR(MAX) NULL"), ("audio_status", "VARCHAR(12) NULL"),
    ("audio_pending_data", "VARBINARY(MAX) NULL"),
)
COLUMNS = [
    ("user_token_wallets", "expires_at", "NVARCHAR(50) NULL"),
    ("billing_plans", "price_3m", "INT NULL"),
    ("billing_plans", "price_6m", "INT NULL"),
    ("billing_plans", "price_12m", "INT NULL"),
    ("billing_plans", "bank_account_info", "NVARCHAR(MAX) NULL"),
    ("subscription_requests", "duration_months", "INT DEFAULT 1"),
    ("users", "day_streak", "INT DEFAULT 0"),
    ("users", "last_practice_date", "DATE NULL"),
    ("users", "estimated_band", "DECIMAL(3, 1) DEFAULT 0.0"),
    ("users", "streak_calendar", "NVARCHAR(MAX) NULL"),
    ("test_sessions", "exam_set_id", "VARCHAR(36) NULL"),
    ("test_sessions", "overall_feedback", "NVARCHAR(MAX) NULL"),
    ("test_sessions", "guest_id", "VARCHAR(100) NULL"),
    *((t, c, d) for t in ("practice_answers", "test_answers") for c, d in _EVIDENCE_COLUMNS),
]
NEW_TABLES = ("token_transactions", "token_reservations", "admin_audit_logs",
              "assessment_audit", "assessment_submissions")


def upgrade() -> None:
    bind = op.get_bind()
    # Tables are created from current app metadata; columns below cover older tables.
    from app.infra.db import Base
    from app.infra.db import models  # noqa: F401

    Base.metadata.create_all(bind, tables=[Base.metadata.tables[n] for n in NEW_TABLES], checkfirst=True)
    insp = sa.inspect(bind)
    for table, column, definition in COLUMNS:
        if column not in {c["name"] for c in insp.get_columns(table)}:
            op.execute(sa.text(f"ALTER TABLE dbo.{table} ADD {column} {definition}"))
    # assessment_submissions.lease_id is part of its create_all definition for new tables.
    if "lease_id" not in {c["name"] for c in sa.inspect(bind).get_columns("assessment_submissions")}:
        op.execute(sa.text("ALTER TABLE dbo.assessment_submissions ADD lease_id VARCHAR(36) NULL"))


def downgrade() -> None:
    raise NotImplementedError("Additive schema sync; downgrade is not supported")
