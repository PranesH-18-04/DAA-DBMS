from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import get_settings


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
    kwargs: dict = {"pool_pre_ping": True}
    if target_url.startswith("postgresql+psycopg"):
        # Disable server-side prepared statements for Supabase PgBouncer transaction pooler
        kwargs["connect_args"] = {"prepare_threshold": None}
    return create_engine(target_url, **kwargs)


engine = build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
