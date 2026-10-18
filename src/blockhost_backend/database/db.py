from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.engine.url import make_url

from blockhost_backend.config.config_manager import get_settings

settings = get_settings()

connect_args = {}
if settings.database_url.startswith("sqlite"):
    try:
        url = make_url(settings.database_url)
        if url.database:
            db_path = Path(url.database)
            # For relative paths like ./database/blockhost.db ensure parent exists.
            if not db_path.is_absolute():
                db_path.parent.mkdir(parents=True, exist_ok=True)
            else:
                db_path.parent.mkdir(parents=True, exist_ok=True)
    except Exception:
        # Best-effort; create_engine will raise a clear error if still invalid.
        pass
    connect_args = {"check_same_thread": False, "timeout": 15.0}

engine_kwargs = {"pool_pre_ping": True, "connect_args": connect_args}
if not settings.database_url.startswith("sqlite"):
    engine_kwargs.update({
        "pool_size": settings.db_pool_size,
        "max_overflow": settings.db_max_overflow,
        "pool_recycle": settings.db_pool_recycle_seconds,
    })

engine = create_engine(settings.database_url, **engine_kwargs)

if settings.database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
