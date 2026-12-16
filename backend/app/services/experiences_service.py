import re
import uuid
from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import desc, func, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import AuditLog, Company, InterviewExperience, Role
from app.services.anonymizer import scrub_experience_fields
from app.services.categorizer import categorize_topics, normalize_round_type
from app.services.embeddings import (
    EmbeddingProvider,
    cosine_similarity,
    get_shared_embedding_provider,
)

RRF_K = 60
MIN_VECTOR_SIMILARITY = 0.22
QUERY_STOPWORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "ask", "asked", "at", "be", "by", "can", "did",
        "do", "does", "experience", "experiences", "for", "from", "how", "i", "in",
        "interview", "interviews", "is", "it", "me", "of", "on", "or", "please",
        "question", "questions", "round", "rounds", "summarize", "summary", "tell",
        "that", "the", "their", "them", "they", "this", "to", "was", "were", "what",
        "when", "where", "which", "who", "why", "with", "you", "your",
    }
)


def _extract_meaningful_tokens(query_text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9_+#.-]+", query_text.lower())
    meaningful = [t for t in tokens if t not in QUERY_STOPWORDS and len(t) > 1]
    return meaningful or tokens


def _get_embedding_provider() -> EmbeddingProvider:
    settings = get_settings()
    return get_shared_embedding_provider(settings.EMBEDDING_MODEL)


def _serialize_public_experience(
    exp: InterviewExperience,
    company_name: str,
    role_title: str,
    *,
    score: float | None = None,
) -> dict[str, Any]:
    """Never includes author_student_id or raw_submission."""
    item = {
        "id": exp.id,
        "company_id": exp.company_id,
        "company_name": company_name,
        "role_id": exp.role_id,
        "role_title": role_title,
        "technologies": list(exp.technologies or []),
        "rounds": list(exp.rounds or []),
        "topics": list(exp.topics or []),
        "technical_questions": list(exp.technical_questions or []),
        "hr_questions": list(exp.hr_questions or []),
        "difficulty": exp.difficulty,
        "preparation_notes": exp.preparation_notes,
        "sanitized_content": exp.sanitized_content,
        "status": exp.status,
        "is_sample": exp.is_sample,
        "created_at": exp.created_at.isoformat() if exp.created_at else None,
        "approved_at": exp.approved_at.isoformat() if exp.approved_at else None,
    }
    if score is not None:
        item["relevance_score"] = round(score, 5)
    return item


def submit_experience(
    db: Session,
    *,
    author_user_id: uuid.UUID,
    company_id: int,
    role_id: int,
    technologies: list[str],
    rounds: list[dict[str, Any]],
    topics: list[str],
    technical_questions: list[str],
    hr_questions: list[str],
    difficulty: str,
    preparation_notes: str,
) -> dict[str, Any]:
    company = db.get(Company, company_id)
    if not company:
        raise LookupError(f"Company ID {company_id} does not exist")
    role = db.get(Role, role_id)
    if not role or role.company_id != company_id:
        raise LookupError(f"Role ID {role_id} does not belong to Company ID {company_id}")

    normalized_rounds = [
        {
            "round_number": int(r.get("round_number", idx + 1)),
            "round_type": normalize_round_type(str(r.get("round_type", "Technical")), str(r.get("summary", ""))),
            "summary": str(r.get("summary", "")),
        }
        for idx, r in enumerate(rounds)
    ]

    scrubbed, sanitized_content = scrub_experience_fields(
        role_title=role.title,
        technologies=technologies,
        rounds=normalized_rounds,
        topics=topics,
        technical_questions=technical_questions,
        hr_questions=hr_questions,
        preparation_notes=preparation_notes,
    )
    auto_topics = categorize_topics(sanitized_content, existing_topics=scrubbed["topics"])

    raw_submission = {
        "technologies": technologies,
        "rounds": rounds,
        "topics": topics,
        "technical_questions": technical_questions,
        "hr_questions": hr_questions,
        "preparation_notes": preparation_notes,
    }

    exp = InterviewExperience(
        author_student_id=author_user_id,
        company_id=company_id,
        role_id=role_id,
        technologies=scrubbed["technologies"],
        rounds=scrubbed["rounds"],
        topics=auto_topics,
        technical_questions=scrubbed["technical_questions"],
        hr_questions=scrubbed["hr_questions"],
        difficulty=difficulty,
        preparation_notes=scrubbed["preparation_notes"],
        sanitized_content=sanitized_content,
        raw_submission=raw_submission,
        status="pending",
        search_tsv=None,
        embedding=None,
        is_sample=False,
    )
    db.add(exp)
    db.commit()
    db.refresh(exp)

    return _serialize_public_experience(exp, company.name, role.title)


def list_my_experiences(db: Session, *, author_user_id: uuid.UUID) -> list[dict[str, Any]]:
    rows = db.execute(
        select(InterviewExperience, Company.name, Role.title)
        .join(Company, Company.id == InterviewExperience.company_id)
        .join(Role, Role.id == InterviewExperience.role_id)
        .where(InterviewExperience.author_student_id == author_user_id)
        .order_by(desc(InterviewExperience.id))
    ).all()
    return [
        {
            "id": exp.id,
            "company_id": exp.company_id,
            "company_name": comp_name,
            "role_id": exp.role_id,
            "role_title": role_title,
            "difficulty": exp.difficulty,
            "topics": list(exp.topics or []),
            "status": exp.status,
            "moderation_note": exp.moderation_note,
            "created_at": exp.created_at.isoformat() if exp.created_at else None,
        }
        for exp, comp_name, role_title in rows
    ]


def _matches_filters(
    exp: InterviewExperience,
    *,
    technology: str | None,
    round_type: str | None,
    topic: str | None,
) -> bool:
    if technology:
        tech_l = technology.strip().lower()
        if not any(tech_l in t.lower() for t in (exp.technologies or [])):
            return False
    if topic:
        top_l = topic.strip().lower()
        if not any(top_l in t.lower() for t in (exp.topics or [])):
            return False
    if round_type:
        rt_l = round_type.strip().lower()
        if not any(rt_l == str(r.get("round_type", "")).lower() for r in (exp.rounds or [])):
            return False
    return True


def search_approved_experiences(
    db: Session,
    *,
    q: str | None = None,
    company_id: int | None = None,
    role_id: int | None = None,
    technology: str | None = None,
    round_type: str | None = None,
    topic: str | None = None,
    limit: int = 20,
    embed_provider: EmbeddingProvider | None = None,
) -> dict[str, Any]:
    """
    Hybrid search over strictly `status = 'approved'` experiences using PostgreSQL FTS +
    pgvector cosine similarity fused with Reciprocal Rank Fusion (RRF).
    """
    stmt = (
        select(InterviewExperience, Company.name, Role.title)
        .join(Company, Company.id == InterviewExperience.company_id)
        .join(Role, Role.id == InterviewExperience.role_id)
        .where(InterviewExperience.status == "approved")
    )
    if company_id is not None:
        stmt = stmt.where(InterviewExperience.company_id == company_id)
    if role_id is not None:
        stmt = stmt.where(InterviewExperience.role_id == role_id)
    stmt = stmt.order_by(desc(InterviewExperience.id))

    rows = db.execute(stmt).all()
    filtered = [
        (exp, comp_name, role_title)
        for exp, comp_name, role_title in rows
        if _matches_filters(exp, technology=technology, round_type=round_type, topic=topic)
    ]

    query_text = (q or "").strip()
    if not query_text:
        return {
            "experiences": [
                _serialize_public_experience(exp, comp, role)
                for exp, comp, role in filtered[:limit]
            ],
            "embedding_warning": None,
        }

    provider = embed_provider or _get_embedding_provider()
    meaningful_tokens = _extract_meaningful_tokens(query_text)
    vec_query_text = " ".join(meaningful_tokens) if meaningful_tokens else query_text
    query_vec, embedding_warning = provider.embed_with_status(vec_query_text)
    filtered_ids = {exp.id for exp, _, _ in filtered}
    by_id = {exp.id: (exp, comp, role) for exp, comp, role in filtered}

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
    fts_ranks: dict[int, int] = {}
    vec_ranks: dict[int, int] = {}

    if dialect_name == "postgresql" and filtered_ids:
        id_list = list(filtered_ids)
        fts_query = " ".join(meaningful_tokens) if meaningful_tokens else query_text
        fts_rows = db.execute(
            text(
                """
                SELECT id
                FROM interview_experiences
                WHERE status = 'approved'
                  AND id = ANY(:ids)
                  AND search_tsv @@ plainto_tsquery('english', :q)
                ORDER BY ts_rank_cd(search_tsv, plainto_tsquery('english', :q)) DESC, id ASC
                LIMIT 50
                """
            ),
            {"ids": id_list, "q": fts_query},
        ).scalars().all()
        for rank_idx, eid in enumerate(fts_rows, start=1):
            fts_ranks[int(eid)] = rank_idx

        vec_literal = "[" + ",".join(f"{x:.6f}" for x in query_vec) + "]"
        vec_rows = db.execute(
            text(
                """
                SELECT id
                FROM interview_experiences
                WHERE status = 'approved'
                  AND id = ANY(:ids)
                  AND embedding IS NOT NULL
                  AND (1.0 - (embedding <=> CAST(:qvec AS vector))) >= :min_sim
                ORDER BY embedding <=> CAST(:qvec AS vector) ASC, id ASC
                LIMIT 50
                """
            ),
            {"ids": id_list, "qvec": vec_literal, "min_sim": MIN_VECTOR_SIMILARITY},
        ).scalars().all()
        for rank_idx, eid in enumerate(vec_rows, start=1):
            vec_ranks[int(eid)] = rank_idx
    else:
        # In-memory Python FTS-equivalent + cosine RRF for SQLite unit tests
        q_tokens = set(meaningful_tokens)
        lex_scored = []
        vec_scored = []
        for exp, comp_name, role_title in filtered:
            haystack = (
                f"{comp_name} {role_title} {exp.sanitized_content} "
                + " ".join(exp.topics or [])
                + " "
                + " ".join(exp.technologies or [])
            ).lower()
            hits = sum(1 for tok in q_tokens if tok in haystack)
            if hits > 0:
                lex_scored.append((hits, exp.id))
            if exp.embedding is not None:
                sim = cosine_similarity(query_vec, list(exp.embedding))
                if sim >= MIN_VECTOR_SIMILARITY:
                    vec_scored.append((sim, exp.id))

        lex_scored.sort(key=lambda x: (-x[0], x[1]))
        vec_scored.sort(key=lambda x: (-x[0], x[1]))
        for rank_idx, (_, eid) in enumerate(lex_scored, start=1):
            fts_ranks[eid] = rank_idx
        for rank_idx, (_, eid) in enumerate(vec_scored, start=1):
            vec_ranks[eid] = rank_idx

    # Reciprocal Rank Fusion: score(d) = 1/(K + r_fts) + 1/(K + r_vec)
    rrf_scores: list[tuple[float, int]] = []
    for eid in filtered_ids:
        score = 0.0
        if eid in fts_ranks:
            score += 1.0 / (RRF_K + fts_ranks[eid])
        if eid in vec_ranks:
            score += 1.0 / (RRF_K + vec_ranks[eid])
        if score > 0.0:
            rrf_scores.append((score, eid))

    rrf_scores.sort(key=lambda x: (-x[0], x[1]))
    results = []
    for score, eid in rrf_scores[:limit]:
        exp, comp, role = by_id[eid]
        results.append(_serialize_public_experience(exp, comp, role, score=score))

    return {
        "experiences": results,
        "embedding_warning": embedding_warning,
    }


def list_moderation_queue(
    db: Session,
    *,
    status_filter: str = "pending",
) -> list[dict[str, Any]]:
    stmt = (
        select(InterviewExperience, Company.name, Role.title)
        .join(Company, Company.id == InterviewExperience.company_id)
        .join(Role, Role.id == InterviewExperience.role_id)
    )
    if status_filter != "all":
        stmt = stmt.where(InterviewExperience.status == status_filter)
    stmt = stmt.order_by(desc(InterviewExperience.id))

    rows = db.execute(stmt).all()
    items = []
    for exp, comp_name, role_title in rows:
        item = _serialize_public_experience(exp, comp_name, role_title)
        # Raw submission is retained and shown ONLY while status == 'pending'
        item["raw_submission"] = exp.raw_submission if exp.status == "pending" else None
        item["moderation_note"] = exp.moderation_note
        items.append(item)
    return items


def moderate_experience(
    db: Session,
    *,
    exp_id: int,
    action: str,
    moderation_note: str | None,
    faculty_id: uuid.UUID,
    embed_provider: EmbeddingProvider | None = None,
) -> dict[str, Any]:
    if action not in {"approve", "reject"}:
        raise ValueError("Action must be 'approve' or 'reject'")

    exp = db.get(InterviewExperience, exp_id)
    if not exp:
        raise LookupError(f"Experience ID {exp_id} not found")

    company = db.get(Company, exp.company_id)
    role = db.get(Role, exp.role_id)

    # Always delete raw_submission upon approve or reject
    exp.raw_submission = None
    exp.moderated_by = faculty_id
    exp.moderation_note = (moderation_note or "").strip() or None

    embedding_warning = None
    if action == "approve":
        exp.status = "approved"
        exp.approved_at = datetime.now(UTC)
        provider = embed_provider or _get_embedding_provider()
        emb, model_used, embedding_warning = provider.embed_with_metadata(exp.sanitized_content)
        exp.embedding = emb
        exp.embedding_model = model_used
        dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"
        if dialect_name == "postgresql":
            exp.search_tsv = func.to_tsvector("english", exp.sanitized_content)
        audit_action = "EXPERIENCE_APPROVED"
    else:
        exp.status = "rejected"
        exp.approved_at = None
        exp.embedding = None
        exp.embedding_model = None
        exp.search_tsv = None
        audit_action = "EXPERIENCE_REJECTED"

    db.add(
        AuditLog(
            actor_user_id=faculty_id,
            action=audit_action,
            details={"experience_id": exp.id, "company_id": exp.company_id, "status": exp.status},
        )
    )
    db.commit()
    db.refresh(exp)

    out = _serialize_public_experience(
        exp,
        company.name if company else "",
        role.title if role else "",
    )
    out["raw_submission"] = None
    out["moderation_note"] = exp.moderation_note
    out["embedding_warning"] = embedding_warning
    return out


def get_top_topics_by_company(db: Session, *, top_n: int = 5) -> dict[int, list[dict[str, Any]]]:
    """Single query aggregating top frequent topics from approved experiences per company."""
    rows = db.execute(
        select(InterviewExperience.company_id, InterviewExperience.topics).where(
            InterviewExperience.status == "approved"
        )
    ).all()
    counts_by_company: dict[int, Counter[str]] = defaultdict(Counter)
    for comp_id, topics in rows:
        for t in topics or []:
            cleaned = str(t).strip()
            if cleaned:
                counts_by_company[comp_id][cleaned] += 1

    return {
        comp_id: [{"topic": topic, "count": cnt} for topic, cnt in counter.most_common(top_n)]
        for comp_id, counter in counts_by_company.items()
    }
