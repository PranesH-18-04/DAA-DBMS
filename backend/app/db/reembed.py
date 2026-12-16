"""
Re-embed all approved interview experiences with the configured fastembed model.

Usage:
    python -m app.db.reembed
"""
from __future__ import annotations

from sqlalchemy import select

from app.core.config import get_settings
from app.db.models import InterviewExperience
from app.db.session import SessionLocal
from app.services.embeddings import EmbeddingProvider


def reembed_approved_experiences(*, require_real_model: bool = True) -> dict:
    settings = get_settings()
    provider = EmbeddingProvider(model_name=settings.EMBEDDING_MODEL, use_fastembed=True)

    with SessionLocal() as db:
        approved = db.scalars(
            select(InterviewExperience)
            .where(InterviewExperience.status == "approved")
            .order_by(InterviewExperience.id)
        ).all()

        if not approved:
            return {"updated": 0, "embedding_model": settings.EMBEDDING_MODEL, "warning": None}

        texts = [exp.sanitized_content for exp in approved]
        vectors, model_used, warning = provider.embed_batch_with_metadata(texts)
        if require_real_model and provider.fallback_active:
            raise RuntimeError(warning or "fastembed unavailable; cannot re-embed with real model")

        for exp, vec in zip(approved, vectors, strict=True):
            exp.embedding = vec
            exp.embedding_model = model_used

        db.commit()
        return {"updated": len(approved), "embedding_model": model_used, "warning": warning}


if __name__ == "__main__":
    result = reembed_approved_experiences(require_real_model=True)
    print("Re-embed complete:", result)
