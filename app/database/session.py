"""SQLAlchemy 2.0 engine, connection pooling, and session lifecycle."""

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def create_db_engine(database_url: str | None = None):
    """Create a pooled SQLAlchemy engine."""
    settings = get_settings()
    url = database_url or settings.effective_database_url
    return create_engine(
        url,
        pool_size=10,
        max_overflow=20,
        pool_pre_ping=True,
        pool_recycle=1800,
        echo=False,
    )


engine = create_db_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_database_health() -> dict[str, str | bool]:
    """Verify PostgreSQL connectivity and PostGIS extension availability."""
    try:
        with engine.connect() as conn:
            pg_version = conn.execute(text("SELECT version();")).scalar_one()
            postgis_version = conn.execute(
                text("SELECT PostGIS_Version();")
            ).scalar_one_or_none()
            return {
                "connected": True,
                "postgres_version": str(pg_version),
                "postgis_version": str(postgis_version) if postgis_version else "unavailable",
            }
    except Exception as exc:
        logger.warning("Database healthcheck failed: %s", exc)
        return {
            "connected": False,
            "error": str(exc),
        }
