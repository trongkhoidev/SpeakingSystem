"""cleanup legacy azure columns

* practice_answers / test_answers: rename azure_result -> speech_diagnostics
  (the data is ASR timing/confidence diagnostics, not Azure output).
* drop completeness_score (hardcoded to 100.0 and never read).

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

_TABLES = ("practice_answers", "test_answers")


def _columns(table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    for table in _TABLES:
        cols = _columns(table)
        if "azure_result" in cols and "speech_diagnostics" not in cols:
            op.execute(sa.text(f"EXEC sp_rename '{table}.azure_result', 'speech_diagnostics', 'COLUMN'"))
        if "completeness_score" in cols:
            op.drop_column(table, "completeness_score")


def downgrade() -> None:
    for table in _TABLES:
        cols = _columns(table)
        if "speech_diagnostics" in cols and "azure_result" not in cols:
            op.execute(sa.text(f"EXEC sp_rename '{table}.speech_diagnostics', 'azure_result', 'COLUMN'"))
        if "completeness_score" not in cols:
            op.add_column(table, sa.Column("completeness_score", sa.DECIMAL(5, 1), nullable=True))
            # Every stored value was the hardcoded 100.0, so this restores the data exactly.
            op.execute(sa.text(f"UPDATE {table} SET completeness_score = 100.0"))
