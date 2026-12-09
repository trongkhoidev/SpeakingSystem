"""Database configuration for Azure SQL via SQLAlchemy 2.0 + pyodbc."""

# pyrefly: ignore [missing-import]
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from app.infra.config import settings

# For Azure SQL + pyodbc
SQLALCHEMY_DATABASE_URL = settings.DATABASE_URL

# pool_pre_ping=True for Azure SQL connections which can drop
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    pool_pre_ping=True,
    hide_parameters=True,
    connect_args={"timeout": 5},
    pool_size=20,
    max_overflow=30,
    pool_recycle=300, # Recycle connections every 5 minutes to avoid Azure timeout
    pool_timeout=30   # Wait up to 30 seconds for a connection from the pool
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 declarative base."""
    pass


@event.listens_for(engine, "connect")
def set_query_timeout(connection, _):
    connection.timeout = 5


def get_db():
    with SessionLocal() as db:
        yield db


def probe_database():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
