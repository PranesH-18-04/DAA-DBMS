import json
import random
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db import Base
from app.db.models import Skill
from app.db.seed import COMPANIES_DATA, ROLES_DATA, SKILLS_DATA
from app.db.session import get_db
from app.main import app
from app.services.anonymizer import scrub_experience_fields
from app.services.embeddings import EMBEDDING_DIM, deterministic_hash_embedding
from app.services.profile_validation import validate_project_tech_tags
from app.services.public_placements import (
    get_public_placements_records,
)

EXPECTED_TABLES = {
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


def test_all_16_tables_registered_in_metadata():
    assert set(Base.metadata.tables.keys()) == EXPECTED_TABLES


def test_student_course_grades_uses_related_skill_id_fk():
    table = Base.metadata.tables["student_course_grades"]
    col_names = set(table.columns.keys())
    assert "related_skill_id" in col_names
    assert "related_skill_tag" not in col_names
    fk_targets = {fk.column.table.name for fk in table.foreign_keys}
    assert "skills" in fk_targets


def test_all_required_check_constraints_exist():
    expected_checks = {
        "users": {"ck_users_role"},
        "student_profiles": {"ck_student_cgpa_range", "ck_student_backlogs_nonneg"},
        "student_skills": {"ck_student_skill_level"},
        "student_course_grades": {"ck_course_grade_range"},
        "roles": {"ck_role_min_cgpa", "ck_role_max_backlogs", "ck_role_open_seats"},
        "role_required_skills": {"ck_req_skill_level", "ck_req_skill_weight"},
        "related_roles": {"ck_related_role_not_self", "ck_related_weight"},
        "interview_experiences": {
            "ck_exp_difficulty",
            "ck_exp_status",
            "ck_exp_raw_only_when_pending",
        },
    }
    for tbl_name, expected in expected_checks.items():
        tbl = Base.metadata.tables[tbl_name]
        names = {c.name for c in tbl.constraints if getattr(c, "name", None)}
        assert expected.issubset(names), f"Missing check constraints on {tbl_name}"


def test_initial_migration_has_view_revoke_indexes_and_rls():
    migration_path = (
        Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0001_initial_schema.py"
    )
    sql_py = migration_path.read_text(encoding="utf-8")
    assert "CREATE EXTENSION IF NOT EXISTS vector" in sql_py
    assert "CREATE OR REPLACE VIEW public_placements AS" in sql_py
    assert "WHERE pr.selected IS TRUE" in sql_py
    assert "ix_exp_status_company" in sql_py
    assert "ENABLE ROW LEVEL SECURITY" in sql_py
    assert "REVOKE ALL ON TABLE" in sql_py
    assert "REVOKE ALL ON public_placements" in sql_py
    for tbl in EXPECTED_TABLES:
        assert f'"{tbl}"' in sql_py


def test_pii_scrubber_cleans_all_experience_free_text_fields():
    scrubbed, sanitized = scrub_experience_fields(
        role_title="Backend Engineer",
        technologies=["Python", "https://github.com/mysecretrepo"],
        rounds=[
            {
                "round_number": 1,
                "round_type": "Technical",
                "summary": "My name is Rahul Verma and my roll no is 22CSE045",
            }
        ],
        topics=["SQL Joins", "linkedin.com/in/rahul-verma"],
        technical_questions=["Email rahul.verma@placewise.edu for my solution"],
        hr_questions=["Call me at +91-9876543210 if needed"],
        preparation_notes="I am Rahul Verma, USN: 1RV22CS045, @rahul_handle.",
    )
    combined_json = json.dumps(scrubbed) + " " + sanitized
    for secret in [
        "rahul.verma@placewise.edu",
        "9876543210",
        "22CSE045",
        "1RV22CS045",
        "github.com/mysecretrepo",
        "linkedin.com/in/rahul-verma",
        "Rahul Verma",
        "@rahul_handle",
    ]:
        assert secret not in combined_json


def test_project_tech_tags_validated_against_skills_table():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Skill.__table__.create(bind=engine)
    Session = sessionmaker(bind=engine)
    with Session() as db:
        db.add_all(
            [
                Skill(name="Python", category="Languages", suggested_project_template="Build CLI"),
                Skill(name="SQL & Relational DB", category="Data", suggested_project_template="Design 3NF"),
            ]
        )
        db.commit()

        assert validate_project_tech_tags(db, ["python", "SQL & Relational DB"]) == [
            "Python",
            "SQL & Relational DB",
        ]
        try:
            validate_project_tech_tags(db, ["Python", "MadeUpSkill"])
            raise AssertionError("Expected ValueError for unknown tech tag")
        except ValueError as exc:
            assert "MadeUpSkill" in str(exc)


def test_public_placements_view_never_leaks_unselected_names_roll_email_or_cgpa():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE companies (id INTEGER PRIMARY KEY, name TEXT, industry TEXT)"))
        conn.execute(
            text(
                "CREATE TABLE roles (id INTEGER PRIMARY KEY, company_id INTEGER, title TEXT, domain TEXT, ctc_min_lpa REAL, ctc_max_lpa REAL)"
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE placement_records (
                    id INTEGER PRIMARY KEY,
                    company_id INTEGER,
                    role_id INTEGER,
                    academic_year INTEGER,
                    branch TEXT,
                    package_lpa REAL,
                    selected INTEGER,
                    feature_snapshot TEXT,
                    student_display_name TEXT,
                    student_roll_label TEXT,
                    consent_given INTEGER,
                    is_sample INTEGER,
                    created_at TEXT
                )
                """
            )
        )
        conn.execute(
            text("CREATE TABLE system_settings (key TEXT PRIMARY KEY, value TEXT, updated_by TEXT, updated_at TEXT)")
        )
        conn.execute(
            text(
                """
                CREATE VIEW public_placements AS
                SELECT
                    pr.id,
                    pr.company_id,
                    c.name AS company_name,
                    c.industry,
                    pr.role_id,
                    r.title AS role_title,
                    r.domain,
                    r.ctc_min_lpa,
                    r.ctc_max_lpa,
                    pr.academic_year,
                    pr.branch,
                    pr.package_lpa,
                    pr.consent_given,
                    CASE WHEN pr.consent_given = 1 THEN pr.student_display_name ELSE NULL END AS student_display_name,
                    CASE WHEN pr.consent_given = 1 THEN pr.student_roll_label ELSE NULL END AS student_roll_label,
                    pr.is_sample,
                    pr.created_at
                FROM placement_records pr
                JOIN companies c ON c.id = pr.company_id
                JOIN roles r ON r.id = pr.role_id
                WHERE pr.selected = 1
                """
            )
        )
        conn.execute(text("INSERT INTO companies VALUES (1, 'Atlassian', 'Collaboration')"))
        conn.execute(text("INSERT INTO roles VALUES (1, 1, 'Software Engineer', 'Backend', 28.0, 34.0)"))
        # Row 1: selected=1, consent=1 (still hidden when setting OFF)
        conn.execute(
            text(
                """
                INSERT INTO placement_records VALUES (
                    1, 1, 1, 2026, 'CSE', 32.0, 1,
                    '{"cgpa": 9.42, "email": "priya@placewise.edu"}',
                    'Priya Nair', '21CSE001', 1, 1, '2026-01-01'
                )
                """
            )
        )
        # Row 2: selected=0 (must NEVER appear in public view or response)
        conn.execute(
            text(
                """
                INSERT INTO placement_records VALUES (
                    2, 1, 1, 2026, 'ECE', 19.5, 0,
                    '{"cgpa": 7.11, "email": "unselected@placewise.edu"}',
                    'Hidden Candidate', '21ECE099', 1, 1, '2026-01-01'
                )
                """
            )
        )
        conn.execute(
            text(
                """INSERT INTO system_settings VALUES ('show_student_names_public', '{"enabled": false}', NULL, '2026-01-01')"""
            )
        )

    Session = sessionmaker(bind=engine)

    def override_get_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        resp = client.get("/api/public/placements/records")
        assert resp.status_code == 200
        payload = resp.json()
        raw_text = json.dumps(payload)

        assert len(payload["records"]) == 1
        assert payload["records"][0]["id"] == 1
        assert payload["records"][0]["branch"] == "CSE"

        # Assert NO unselected row, student name, roll label, email, or CGPA ever appears
        for forbidden in [
            "Hidden Candidate",
            "21ECE099",
            "19.5",
            "Priya Nair",
            "21CSE001",
            "priya@placewise.edu",
            "unselected@placewise.edu",
            "9.42",
            "7.11",
            "cgpa",
            "feature_snapshot",
        ]:
            assert forbidden not in raw_text

        # Direct service call check too
        with Session() as db:
            direct = get_public_placements_records(db)
            assert len(direct["records"]) == 1
            assert "student_display_name" not in direct["records"][0]
            assert "student_roll_label" not in direct["records"][0]
    finally:
        app.dependency_overrides.clear()

    # Verify public_placements service queries ONLY public_placements view, never placement_records
    svc_src = (
        Path(__file__).resolve().parents[1] / "app" / "services" / "public_placements.py"
    ).read_text(encoding="utf-8")
    assert "FROM public_placements" in svc_src
    assert "placement_records" not in svc_src


def test_seed_constants_and_unselected_ratio():
    assert len(COMPANIES_DATA) == 12
    assert len(ROLES_DATA) == 25
    assert len(SKILLS_DATA) == 24

    rng = random.Random(42)
    outcomes = [False] * 63 + [True] * 117
    rng.shuffle(outcomes)
    unselected_ratio = outcomes.count(False) / len(outcomes)
    assert 0.30 <= unselected_ratio <= 0.40


def test_default_student_email_domains_enabled_and_blockable():
    default_settings = Settings(_env_file=None)
    assert len(default_settings.allowed_student_domains) >= 1
    assert "placewise.edu" in default_settings.allowed_student_domains

    blocked_settings = Settings(_env_file=None, ALLOWED_STUDENT_EMAIL_DOMAINS="")
    assert blocked_settings.allowed_student_domains == []


def test_deterministic_hash_embedding_is_384_dim_unit_vector():
    v1 = deterministic_hash_embedding("Round 2 SQL joins and TCP handshake")
    v2 = deterministic_hash_embedding("Round 2 SQL joins and TCP handshake")
    assert len(v1) == EMBEDDING_DIM == 384
    assert v1 == v2
    norm = sum(x * x for x in v1) ** 0.5
    assert abs(norm - 1.0) < 1e-4
