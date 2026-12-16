from typing import Annotated

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal, get_db
from app.services.public_placements import (
    get_public_placements_records,
    get_public_placements_summary,
)

settings = get_settings()

app = FastAPI(
    title="PlaceWise API",
    version="0.1.0",
    description="Campus Placement Analytics, Skill-Gap, Selection Chances, and Grounded Interview RAG API",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health_check():
    db_ok = False
    pgvector_ok = False
    error_detail = None
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            db_ok = True
            ext = db.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")
            ).scalar()
            pgvector_ok = bool(ext)
    except SQLAlchemyError as exc:
        error_detail = type(exc).__name__

    return {
        "status": "ok" if (db_ok and pgvector_ok) else "degraded",
        "app": settings.APP_NAME,
        "database_connected": db_ok,
        "pgvector_enabled": pgvector_ok,
        "signup_domains_configured": len(settings.allowed_student_domains) > 0,
        "llm_provider": settings.LLM_PROVIDER,
        "error": error_detail,
    }


@app.get("/api/public/placements/summary")
def public_placements_summary(
    db: Annotated[Session, Depends(get_db)],
    year: int | None = Query(default=None, ge=2000, le=2100),
    branch: str | None = Query(default=None, max_length=32),
):
    return get_public_placements_summary(db, year=year, branch=branch)


@app.get("/api/public/placements/records")
def public_placements_records(
    db: Annotated[Session, Depends(get_db)],
    year: int | None = Query(default=None, ge=2000, le=2100),
    branch: str | None = Query(default=None, max_length=32),
    company: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return get_public_placements_records(
        db, year=year, branch=branch, company=company, limit=limit, offset=offset
    )
