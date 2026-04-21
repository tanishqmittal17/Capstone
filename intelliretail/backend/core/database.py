"""
This file sets up the async PostgreSQL database engine and session for IntelliRetail.
It connects to core/config.py for the URL and is used by every router and agent that needs DB access.
"""

from typing import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from backend.core.config import settings
from backend.models.db_models import Base


# Build the async database engine from the URL in settings.
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
)

# Session factory that creates async DB sessions on demand.
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


# Create all database tables. The app requires PostgreSQL in production; if
# initialization fails, raise an explicit error so the operator can fix DB
# credentials or create the database. This avoids silently falling back to
# SQLite which may hide configuration issues.
async def create_tables() -> None:
    """Run once on app startup to initialize the schema against the configured DB.

    Raises a RuntimeError with actionable guidance when the DB is unreachable.
    """
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
    except Exception as e:
        msg = (
            "Failed to initialize the PostgreSQL database.\n"
            "Check that PostgreSQL is running, the `DATABASE_URL` in intelliretail/.env is correct,\n"
            "and that the database exists and is accessible by the configured user.\n"
            f"Underlying error: {e}"
        )
        print(msg)
        raise RuntimeError(msg)


# FastAPI dependency: yields one DB session per request, then closes it.
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Use this as Depends(get_db_session) in any FastAPI route."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
