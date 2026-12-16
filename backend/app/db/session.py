from collections.abc import Callable
from typing import TypeVar

from sqlalchemy import create_engine
from sqlalchemy.exc import InterfaceError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

T = TypeVar("T")

_TRANSIENT_DB_MARKERS = (
    "server closed the connection",
    "connection reset",
    "econnreset",
    "broken pipe",
    "ssl syscall",
    "terminating connection",
    "unexpected eof",
    "connection not open",
    "the connection is closed",
)


def normalize_pg_url(url: str) -> str:
    """Ensure SQLAlchemy uses psycopg v3 driver for PostgreSQL URLs."""
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://") and "+psycopg" not in url:
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


class Base(DeclarativeBase):
    pass


def build_engine(url: str | None = None):
    settings = get_settings()
    target_url = normalize_pg_url(url or settings.DATABASE_URL)
    kwargs: dict = {"pool_pre_ping": True, "pool_recycle": 300}
    if target_url.startswith("postgresql+psycopg"):
        # Disable server-side prepared statements for Supabase PgBouncer transaction pooler
        kwargs["connect_args"] = {"prepare_threshold": None, "connect_timeout": 10}
    return create_engine(target_url, **kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def _is_transient_disconnect(exc: Exception) -> bool:
    if getattr(exc, "connection_invalidated", False):
        return True
    msg = str(exc).lower()
    return any(marker in msg for marker in _TRANSIENT_DB_MARKERS)


def run_with_db_retry(
    operation: Callable[[Session], T],
    session_factory: Callable[[], Session] = SessionLocal,
) -> T:
    """
    Execute a DB operation and retry ONCE with a fresh connection if Supabase/Postgres
    drops an idle pooled connection (ECONNRESET / server closed the connection).
    """
    last_exc: Exception | None = None
    for attempt in range(2):
        db = session_factory()
        try:
            return operation(db)
        except (OperationalError, InterfaceError) as exc:
            db.rollback()
            last_exc = exc
            if attempt == 0 and _is_transient_disconnect(exc):
                continue
            raise
        finally:
            db.close()
    assert last_exc is not None
    raise last_exc


def with_db_retry(db: Session, operation: Callable[[Session], T]) -> T:
    """
    Execute an operation on an injected Session; if a transient disconnect occurs,
    roll back and retry once with a brand-new SessionLocal() connection.
    """
    try:
        return operation(db)
    except (OperationalError, InterfaceError) as exc:
        db.rollback()
        if not _is_transient_disconnect(exc):
            raise
        with SessionLocal() as fresh_db:
            return operation(fresh_db)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
