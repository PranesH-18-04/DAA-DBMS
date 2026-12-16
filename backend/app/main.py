import logging
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal, get_db, with_db_retry
from app.routers import assistant, auth, faculty, student
from app.services.public_placements import (
    get_public_companies,
    get_public_placements_records,
    get_public_placements_summary,
)

settings = get_settings()
logger = logging.getLogger("placewise.startup")


def _check_embedding_model_consistency(db: Session, expected_model: str) -> tuple[list[str], bool, str | None]:
    """Check whether approved interview_experiences vectors match the configured embedding model."""
    rows = db.execute(
        text(
            "SELECT DISTINCT COALESCE(embedding_model, 'NULL') "
            "FROM interview_experiences WHERE status = 'approved'"
        )
    ).scalars().all()
    stored_models = sorted(str(m) for m in rows)
    mismatch = any(m != expected_model for m in stored_models)
    warning: str | None = None
    if mismatch:
        warning = (
            f"Approved experience embeddings use {stored_models}, which differs from configured "
            f"EMBEDDING_MODEL='{expected_model}'. Run `python -m app.db.reembed`."
        )
    return stored_models, mismatch, warning


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        with SessionLocal() as db:
            stored, mismatch, warning = _check_embedding_model_consistency(
                db, settings.EMBEDDING_MODEL
            )
            if mismatch and warning:
                logger.warning(warning)
            elif stored:
                logger.info("Embedding model verified: %s", stored)
    except SQLAlchemyError as exc:
        logger.warning("Startup embedding model check skipped (%s)", type(exc).__name__)
    yield


app = FastAPI(
    title="PlaceWise API",
    version="0.2.0",
    description="Campus Placement Analytics, Skill-Gap, Selection Chances, and Grounded Interview RAG API",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(faculty.router)
app.include_router(student.router)
app.include_router(assistant.router)


@app.get("/api/health")
def health_check():
    db_ok = False
    pgvector_ok = False
    stored_embedding_models: list[str] = []
    embedding_model_mismatch = False
    embedding_warning: str | None = None
    error_detail = None
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            db_ok = True
            try:
                ext = db.execute(
                    text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
                ).scalar()
                pgvector_ok = bool(ext)
            except SQLAlchemyError:
                pgvector_ok = False
            (
                stored_embedding_models,
                embedding_model_mismatch,
                embedding_warning,
            ) = _check_embedding_model_consistency(db, settings.EMBEDDING_MODEL)
    except SQLAlchemyError as exc:
        error_detail = type(exc).__name__

    return {
        "status": "ok" if (db_ok and pgvector_ok) else "degraded",
        "app": settings.APP_NAME,
        "demo_mode": settings.DEMO_MODE,
        "database_connected": db_ok,
        "pgvector_enabled": pgvector_ok,
        "signup_domains_configured": len(settings.allowed_student_domains) > 0,
        "llm_provider": settings.LLM_PROVIDER,
        "embedding_model": settings.EMBEDDING_MODEL,
        "stored_embedding_models": stored_embedding_models,
        "embedding_model_mismatch": embedding_model_mismatch,
        "embedding_warning": embedding_warning,
        "error": error_detail,
    }


@app.get("/api/public/placements/summary")
def public_placements_summary(
    db: Annotated[Session, Depends(get_db)],
    year: int | None = Query(default=None, ge=2000, le=2100),
    branch: str | None = Query(default=None, max_length=32),
):
    return with_db_retry(db, lambda s: get_public_placements_summary(s, year=year, branch=branch))


@app.get("/api/public/placements/records")
def public_placements_records(
    db: Annotated[Session, Depends(get_db)],
    year: int | None = Query(default=None, ge=2000, le=2100),
    branch: str | None = Query(default=None, max_length=32),
    company: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return with_db_retry(
        db,
        lambda s: get_public_placements_records(
            s, year=year, branch=branch, company=company, limit=limit, offset=offset
        ),
    )


@app.get("/api/public/companies")
def public_companies(db: Annotated[Session, Depends(get_db)]):
    return {"companies": with_db_retry(db, get_public_companies)}
