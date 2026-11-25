"""Idempotent schema patches, applied at startup.

Each patch runs only when its column is missing, so re-running is safe. A failing
patch raises and is logged by the caller instead of being silently skipped.
"""

import logging

from sqlalchemy import text

from app.core.database import engine

logger = logging.getLogger(__name__)

# (table, column, column definition). Names are constants, never user input.
COLUMN_PATCHES = [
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
    ("test_sessions", "exam_set_id", "NVARCHAR(36) NULL"),
    ("test_sessions", "overall_feedback", "NVARCHAR(MAX) NULL"),
    ("test_sessions", "guest_id", "NVARCHAR(100) NULL"),
]


def _column_exists(conn, table: str, column: str) -> bool:
    row = conn.execute(
        text(
            "SELECT 1 FROM INFORMATION_SCHEMA.COLUMNS "
            "WHERE TABLE_NAME = :table AND COLUMN_NAME = :column"
        ),
        {"table": table, "column": column},
    ).first()
    return row is not None


def migrate():
    with engine.begin() as conn:
        for table, column, definition in COLUMN_PATCHES:
            if _column_exists(conn, table, column):
                continue
            conn.execute(text(f"ALTER TABLE {table} ADD {column} {definition}"))
            logger.info(f"Added {column} to {table}")
    logger.info("Migration complete.")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    migrate()
