"""Create/upgrade the database schema by applying all Alembic migrations."""

from pathlib import Path

from alembic import command
from alembic.config import Config

if __name__ == "__main__":
    command.upgrade(Config(str(Path(__file__).resolve().parent / "alembic.ini")), "head")
    print("Database schema is up to date.")
