"""SQLAlchemy engine/session (PostgreSQL in production, SQLite allowed for tests/local)."""
from __future__ import annotations

import logging
import time

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import get_settings

log = logging.getLogger(__name__)
_url = get_settings().database_url
engine = create_engine(
    _url,
    pool_pre_ping=True,
    connect_args={"check_same_thread": False} if _url.startswith("sqlite") else {},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db(retries: int = 20, delay: float = 2.0) -> None:
    """Wait for the database (Docker start-up race) and create tables."""
    from app import models  # noqa: F401  (register models)

    for attempt in range(1, retries + 1):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(engine)
            return
        except Exception as exc:  # noqa: BLE001
            log.warning("Database not ready (%s/%s): %s", attempt, retries, exc)
            if attempt == retries:
                raise
            time.sleep(delay)
