"""Idempotent schema patches, applied at startup.

Each patch runs only when its column is missing, so re-running is safe. A failing
patch raises and is logged by the caller instead of being silently skipped.
"""

import logging
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.schema import CreateIndex

from app.infra.db import Base, engine
from app.infra.db.models import CHECKS

logger = logging.getLogger(__name__)

# (table, column, column definition). Names are constants, never user input.
COLUMN_PATCHES = [
    ("assessment_submissions", "lease_id", "VARCHAR(36) NULL"),
    ("user_token_wallets", "expires_at", "NVARCHAR(50) NULL"),
    ("billing_plans", "price_3m", "INT NULL"),
    ("billing_plans", "price_6m", "INT NULL"),
    ("billing_plans", "price_12m", "INT NULL"),
    ("subscription_requests", "duration_months", "INT DEFAULT 1"),
    ("users", "day_streak", "INT DEFAULT 0"),
    ("users", "last_practice_date", "DATE NULL"),
    ("users", "estimated_band", "DECIMAL(3, 1) DEFAULT 0.0"),
    ("users", "streak_calendar", "NVARCHAR(MAX) NULL"),
    ("billing_plans", "bank_account_info", "NVARCHAR(MAX) NULL"),
    ("test_sessions", "exam_set_id", "VARCHAR(36) NULL"),
    ("test_sessions", "overall_feedback", "NVARCHAR(MAX) NULL"),
    ("test_sessions", "guest_id", "VARCHAR(100) NULL"),
]


def _column_exists(conn, table: str, column: str) -> bool:
    row = conn.execute(
        text(
            "SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_SCHEMA = SCHEMA_NAME() AND TABLE_NAME = :table AND COLUMN_NAME = :column"
        ),
        {"table": table, "column": column},
    ).first()
    return row is not None


def migrate(bind=engine):
    """Serialize SQL Server startup migrations and apply schema additions in one transaction."""
    violations = {}
    with bind.begin() as conn:
        conn.exec_driver_sql("""
            DECLARE @result INT;
            EXEC @result = sp_getapplock @Resource='lexilearn-schema', @LockMode='Exclusive', @LockTimeout=30000;
            IF @result < 0 THROW 51000, 'Could not acquire migration lock', 1;
        """)
        Base.metadata.create_all(conn)
        patches = [*COLUMN_PATCHES, *(
            (table, name, definition)
            for table in ("practice_answers", "test_answers")
            for name, definition in (
                ("idempotency_key", "VARCHAR(64) NULL"), ("request_id", "VARCHAR(100) NULL"),
                ("provider", "VARCHAR(40) NULL"), ("model", "VARCHAR(100) NULL"),
                ("speech_evidence", "NVARCHAR(MAX) NULL"), ("audio_status", "VARCHAR(12) NULL"),
                ("audio_pending_data", "VARBINARY(MAX) NULL"),
            )
        )]
        for table, column, definition in patches:
            if not _column_exists(conn, table, column):
                conn.exec_driver_sql(f"ALTER TABLE dbo.{table} ADD {column} {definition}")
                logger.info("migration_column_added", extra={"table": table, "column": column})

        for table in Base.metadata.sorted_tables:
            existing = {index["name"] for index in inspect(conn).get_indexes(table.name)}
            for index in table.indexes:
                if index.name not in existing:
                    conn.execute(CreateIndex(index))

        for table, checks in CHECKS.items():
            existing = dict(conn.execute(text(
                "SELECT name, is_not_trusted FROM sys.check_constraints WHERE parent_object_id = OBJECT_ID(:table)"
            ), {"table": f"dbo.{table}"}).tuples().all())
            for column, condition in checks.items():
                name = f"ck_{table}_{column}"
                if name in existing and not existing[name]:
                    continue
                count = conn.exec_driver_sql(f"SELECT COUNT_BIG(*) FROM dbo.{table} WHERE NOT ({condition})").scalar_one()
                if count:
                    violations[name] = count
                    logger.warning("migration_legacy_check_violations", extra={"constraint": name, "rows": count})
                if name not in existing:
                    mode = "NOCHECK" if count else "CHECK"
                    conn.exec_driver_sql(f"ALTER TABLE dbo.{table} WITH {mode} ADD CONSTRAINT {name} CHECK ({condition})")

        conn.exec_driver_sql("DROP INDEX IF EXISTS ix_users_id ON dbo.users")
        for raw in Path(__file__).with_name("create_triggers.sql").read_text().split("\nGO"):
            batch = raw.strip()
            if not batch:
                continue
            if batch.startswith("CREATE OR ALTER TRIGGER "):
                name = batch.split()[4]
                current = conn.execute(text("SELECT OBJECT_DEFINITION(OBJECT_ID(:name))"), {"name": name}).scalar_one()
                if current and current.strip() == batch:
                    continue
            conn.exec_driver_sql(batch)
    return violations


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    migrate()
