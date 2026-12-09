"""SQLAlchemy access shared by domain repositories."""

from sqlalchemy import func
from sqlalchemy.exc import OperationalError as DatabaseUnavailable
from sqlalchemy.exc import IntegrityError as ConcurrentWrite
from sqlalchemy.exc import DBAPIError as DatabaseError
from sqlalchemy.orm import Session as DbSession


def select_rows(db: DbSession, *entities):
    """Start a repository query for a domain's persisted entities."""
    return db.query(*entities)


def get_row(db: DbSession, model, key, **options):
    return db.get(model, key, **options)


def random_order(db: DbSession):
    return func.newid() if db.get_bind().dialect.name == "mssql" else func.random()
