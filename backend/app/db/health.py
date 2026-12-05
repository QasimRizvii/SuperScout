"""
SuperScout Backend — Database Health Check

Provides a lightweight database connectivity check using a simple
SELECT 1 query. Never exposes credentials or connection details.
"""
from typing import Any, Dict, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.session import SessionLocal

logger = get_logger(__name__)


def check_database_health(db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Check whether the database is reachable.

    Accepts an optional injected SQLAlchemy Session (e.g. from FastAPI Depends(get_db)).
    When omitted, opens a short-lived session via SessionLocal().
    Never raises an exception — failures are captured and reported gracefully.

    Returns:
        {
            "status": "healthy" | "unavailable",
            "detail": "Optional error description"
        }
    """
    try:
        if db is not None:
            db.execute(text("SELECT 1"))
        else:
            with SessionLocal() as session:
                session.execute(text("SELECT 1"))
        return {"status": "healthy"}
    except Exception as exc:
        logger.warning("Database health check failed: %s", str(exc))
        return {
            "status": "unavailable",
            "detail": "Database is not reachable. Check DATABASE_URL and ensure PostgreSQL is running.",
        }
