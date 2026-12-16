"""
Live PostgreSQL + pgvector integration tests for Phase 1.

Run against a live Supabase or local-db PostgreSQL instance:
    pytest -m integration -v
"""
import json
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings
from app.db.models import (
    Company,
    InterviewExperience,
    Role,
    StudentProfile,
    StudentSkill,
    User,
)
from app.db.seed import run_seed
from app.services.public_placements import (
    get_public_placements_records,
    get_public_placements_summary,
)

ALL_16_TABLES = {
    "users",
    "faculty_invites",
    "student_profiles",
    "skills",
    "student_skills",
    "student_course_grades",
    "student_projects",
    "companies",
    "roles",
    "role_required_skills",
    "related_roles",
    "student_target_roles",
    "placement_records",
    "interview_experiences",
    "system_settings",
    "audit_logs",
}


def _get_live_engine():
    settings = get_settings()
    url = settings.effective_direct_url
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://") :]
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    engine = create_engine(url, pool_pre_ping=True)
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        pytest.skip(f"Live PostgreSQL unavailable ({type(exc).__name__})")
    return engine


@pytest.mark.integration
def test_live_pg_rls_policies_extension_indexes_and_privileges():
    engine = _get_live_engine()
    with engine.connect() as conn:
        # 1. All 16 tables have relrowsecurity = true
        rls_rows = conn.execute(
            text(
                """
                SELECT c.relname, c.relrowsecurity
                FROM pg_class c
                JOIN pg_namespace n ON n.oid = c.relnamespace
                WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname <> 'alembic_version'
                ORDER BY c.relname
                """
            )
        ).fetchall()
        rls_map = {name: bool(flag) for name, flag in rls_rows}
        assert set(rls_map.keys()) == ALL_16_TABLES
        assert all(rls_map.values()), f"Tables missing RLS: {rls_map}"

        # 2. pg_policies must be empty
        policy_count = conn.execute(
            text("SELECT COUNT(*) FROM pg_policies WHERE schemaname = 'public'")
        ).scalar()
        assert policy_count == 0

        # 3. vector extension, GIN index, and HNSW index exist
        ext_name = conn.execute(
            text("SELECT extname FROM pg_extension WHERE extname = 'vector'")
        ).scalar()
        assert ext_name == "vector"

        idx_rows = conn.execute(
            text(
                """
                SELECT indexname, indexdef
                FROM pg_indexes
                WHERE schemaname = 'public' AND tablename = 'interview_experiences'
                """
            )
        ).fetchall()
        idx_defs = {name: defn for name, defn in idx_rows}
        assert "ix_exp_search_tsv" in idx_defs and "USING gin" in idx_defs["ix_exp_search_tsv"]
        assert "ix_exp_embedding_hnsw" in idx_defs and "USING hnsw" in idx_defs["ix_exp_embedding_hnsw"]

        # 4. anon/authenticated (if those roles exist) have zero privileges on any table
        priv_count = conn.execute(
            text(
                """
                SELECT COUNT(*)
                FROM information_schema.role_table_grants
                WHERE table_schema = 'public' AND grantee IN ('anon', 'authenticated')
                """
            )
        ).scalar()
        assert priv_count == 0


@pytest.mark.integration
def test_live_pg_seed_idempotent_and_public_view_clean():
    engine = _get_live_engine()
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        first = run_seed(db)
        second = run_seed(db)
        assert first == second
        assert first["companies"] == 12
        assert first["roles"] == 25
        assert first["placement_records"] == 180
        assert first["interview_experiences"] == 50
        assert first["students"] == 30

        unselected_count = db.execute(
            text("SELECT COUNT(*) FROM placement_records WHERE selected IS FALSE")
        ).scalar()
        assert 54 <= unselected_count <= 72  # 30-40% of 180

        view_count = db.execute(text("SELECT COUNT(*) FROM public_placements")).scalar()
        assert view_count == 180 - unselected_count
        null_check = db.execute(
            text(
                "SELECT COUNT(student_display_name), COUNT(student_roll_label) FROM public_placements"
            )
        ).one()
        assert null_check == (0, 0)

        pub_recs = get_public_placements_records(db, limit=200)
        pub_sum = get_public_placements_summary(db)
        assert pub_sum["kpis"]["total_offers"] == view_count
        serialized = json.dumps({"records": pub_recs, "summary": pub_sum})
        assert "student_display_name" not in serialized
        assert "student_roll_label" not in serialized
        assert "cgpa" not in serialized
        assert "@placewise.edu" not in serialized


@pytest.mark.integration
def test_live_pg_check_constraints_reject_bad_rows():
    engine = _get_live_engine()
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    with Session() as db:
        user = db.query(User).filter(User.role == "student").first()
        profile = db.query(StudentProfile).first()
        company = db.query(Company).first()
        role = db.query(Role).first()
        assert user and profile and company and role

        # 1. cgpa = 11 fails ck_student_cgpa_range (using valid faculty user_id so FK passes)
        faculty_user = db.query(User).filter(User.role == "faculty").first()
        assert faculty_user
        with pytest.raises(IntegrityError) as exc_cgpa:
            db.add(
                StudentProfile(
                    id=uuid.uuid4(),
                    user_id=faculty_user.id,
                    roll_number="BAD999",
                    branch="CSE",
                    graduation_year=2026,
                    cgpa=11.0,
                    active_backlogs=0,
                    interests=[],
                )
            )
            db.flush()
        assert "ck_student_cgpa_range" in str(exc_cgpa.value)
        db.rollback()

        # 2. level = 9 fails ck_student_skill_level
        with pytest.raises(IntegrityError) as exc_lvl:
            db.add(StudentSkill(student_id=profile.id, skill_id=1, level=9))
            db.flush()
        assert "ck_student_skill_level" in str(exc_lvl.value)
        db.rollback()

        # 3. status = 'x' fails ck_exp_status
        with pytest.raises(IntegrityError) as exc_status:
            db.add(
                InterviewExperience(
                    company_id=company.id,
                    role_id=role.id,
                    difficulty="easy",
                    sanitized_content="test",
                    status="x",
                )
            )
            db.flush()
        assert "ck_exp_status" in str(exc_status.value)
        db.rollback()

        # 4. approved experience with raw_submission != NULL fails ck_exp_raw_only_when_pending
        with pytest.raises(IntegrityError) as exc_raw:
            db.add(
                InterviewExperience(
                    company_id=company.id,
                    role_id=role.id,
                    difficulty="easy",
                    sanitized_content="test",
                    status="approved",
                    raw_submission={"preparation_notes": "should fail"},
                )
            )
            db.flush()
        assert "ck_exp_raw_only_when_pending" in str(exc_raw.value)
        db.rollback()


@pytest.mark.integration
def test_live_pg_approved_experiences_use_configured_fastembed_model():
    settings = get_settings()
    engine = _get_live_engine()
    with engine.connect() as conn:
        distinct_models = conn.execute(
            text(
                "SELECT DISTINCT COALESCE(embedding_model, 'NULL') "
                "FROM interview_experiences WHERE status = 'approved'"
            )
        ).scalars().all()
        assert set(distinct_models) == {settings.EMBEDDING_MODEL}
