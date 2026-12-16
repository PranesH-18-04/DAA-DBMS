import csv
import io

# Reuse SQLite compilation & bind/result adapters registered in phase5 test helper or register safely
import uuid

import pytest
from fastapi.testclient import TestClient
from pgvector.sqlalchemy import Vector
from sqlalchemy import create_engine, select
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.db.models import (
    AuditLog,
    Company,
    InterviewExperience,
    PlacementRecord,
    RelatedRole,
    Role,
    RoleRequiredSkill,
    Skill,
    StudentProfile,
    User,
)
from app.db.session import get_db
from app.main import app


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):
    return "TEXT"


@compiles(ARRAY, "sqlite")
def _compile_array_sqlite(element, compiler, **kw):
    return "TEXT"


@compiles(TSVECTOR, "sqlite")
def _compile_tsvector_sqlite(element, compiler, **kw):
    return "TEXT"


@compiles(Vector, "sqlite")
def _compile_vector_sqlite(element, compiler, **kw):
    return "TEXT"


@pytest.fixture()
def phase6_env():
    rate_limiter.reset()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for tbl in [
        User.__table__,
        StudentProfile.__table__,
        Skill.__table__,
        Company.__table__,
        Role.__table__,
        RoleRequiredSkill.__table__,
        RelatedRole.__table__,
        PlacementRecord.__table__,
        InterviewExperience.__table__,
        AuditLog.__table__,
    ]:
        tbl.create(bind=engine)

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        s1 = Skill(id=1, name="Python", category="Languages", suggested_project_template="Build CLI")
        s2 = Skill(id=2, name="SQL & Relational DB", category="Data", suggested_project_template="Design DB")
        db.add_all([s1, s2])
        db.flush()

        c1 = Company(id=1, name="=MALICIOUS_FORMULA_CORP", industry="+SUM(1,2)", is_sample=True)
        c2 = Company(id=2, name="Cisco", industry="Networking", is_sample=True)
        db.add_all([c1, c2])
        db.flush()

        r1 = Role(
            id=1,
            company_id=1,
            title="@SDE-Role",
            domain="Backend",
            min_cgpa=7.0,
            max_backlogs=0,
            allowed_branches=["CSE", "IT"],
            ctc_min_lpa=20.0,
            ctc_max_lpa=26.0,
            open_seats=4,
            is_sample=True,
        )
        r2 = Role(
            id=2,
            company_id=2,
            title="Network Engineer",
            domain="Networking",
            min_cgpa=7.0,
            max_backlogs=0,
            allowed_branches=["CSE", "ECE"],
            ctc_min_lpa=16.0,
            ctc_max_lpa=20.0,
            open_seats=5,
            is_sample=True,
        )
        db.add_all([r1, r2])
        db.flush()

        fac = User(
            id=uuid.uuid4(),
            email="fac6@placewise.edu",
            password_hash=hash_password("FacultyPass123!"),
            role="faculty",
            full_name="Faculty 6",
            is_active=True,
        )
        stu1 = User(
            id=uuid.uuid4(),
            email="stu6a@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student 6A",
            is_active=True,
        )
        stu2 = User(
            id=uuid.uuid4(),
            email="stu6b@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student 6B",
            is_active=True,
        )
        db.add_all([fac, stu1, stu2])
        db.flush()

        db.add_all(
            [
                StudentProfile(
                    id=uuid.uuid4(),
                    user_id=stu1.id,
                    roll_number="22CSE601",
                    branch="CSE",
                    graduation_year=2026,
                    cgpa=8.4,
                    active_backlogs=0,
                    interests=["Backend"],
                ),
                StudentProfile(
                    id=uuid.uuid4(),
                    user_id=stu2.id,
                    roll_number="22ECE602",
                    branch="ECE",
                    graduation_year=2026,
                    cgpa=8.1,
                    active_backlogs=0,
                    interests=["Networking"],
                ),
            ]
        )
        db.flush()

        db.add_all(
            [
                PlacementRecord(
                    company_id=1,
                    role_id=1,
                    academic_year=2025,
                    branch="CSE",
                    package_lpa=24.0,
                    selected=True,
                    feature_snapshot={"cgpa": 8.8, "backlogs": 0, "branch": "CSE", "skill_fit_score": 0.8, "skill_coverage": 0.8},
                    student_display_name="Existing Consented",
                    student_roll_label="22CSE001",
                    consent_given=True,
                    is_sample=True,
                ),
                PlacementRecord(
                    company_id=2,
                    role_id=2,
                    academic_year=2025,
                    branch="ECE",
                    package_lpa=18.0,
                    selected=False,
                    feature_snapshot={"cgpa": 7.1, "backlogs": 0, "branch": "ECE", "skill_fit_score": 0.4, "skill_coverage": 0.4},
                    student_display_name=None,
                    student_roll_label=None,
                    consent_given=False,
                    is_sample=True,
                ),
                InterviewExperience(
                    author_student_id=stu1.id,
                    company_id=2,
                    role_id=2,
                    technologies=["C++"],
                    rounds=[{"round_number": 1, "round_type": "OA", "summary": "Routing"}],
                    topics=["BGP"],
                    technical_questions=["Explain OSPF vs BGP."],
                    hr_questions=[],
                    difficulty="medium",
                    preparation_notes="Study networking.",
                    sanitized_content="Study networking.",
                    status="approved",
                    is_sample=True,
                ),
                InterviewExperience(
                    author_student_id=stu2.id,
                    company_id=1,
                    role_id=1,
                    technologies=["Python"],
                    rounds=[{"round_number": 1, "round_type": "Technical", "summary": "SQL"}],
                    topics=["SQL"],
                    technical_questions=["Joins"],
                    hr_questions=[],
                    difficulty="hard",
                    preparation_notes="Study SQL.",
                    sanitized_content="Study SQL.",
                    raw_submission={"preparation_notes": "Study SQL."},
                    status="pending",
                    is_sample=True,
                ),
                InterviewExperience(
                    author_student_id=stu2.id,
                    company_id=2,
                    role_id=2,
                    technologies=["Linux"],
                    rounds=[{"round_number": 1, "round_type": "HR", "summary": "Intro"}],
                    topics=["OS"],
                    technical_questions=["Threads"],
                    hr_questions=[],
                    difficulty="easy",
                    preparation_notes="Too brief.",
                    sanitized_content="Too brief.",
                    status="rejected",
                    is_sample=True,
                ),
            ]
        )
        db.commit()

    test_settings = Settings(_env_file=None, DEMO_MODE=True)

    def override_get_db():
        with Session() as db:
            yield db

    def override_get_settings():
        return test_settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    try:
        yield TestClient(app), Session
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_faculty_dashboard_and_catalog_crud_write_audit_logs(phase6_env):
    client, Session = phase6_env

    # Student blocked (403)
    client.post(
        "/api/auth/student/login",
        json={"email": "stu6a@placewise.edu", "password": "StudentPass123!"},
    )
    assert client.get("/api/faculty/dashboard").status_code == 403

    fac_login = client.post(
        "/api/auth/faculty/login",
        json={"email": "fac6@placewise.edu", "password": "FacultyPass123!"},
    )
    csrf = fac_login.json()["csrf_token"]

    # Dashboard breakdown
    dash = client.get("/api/faculty/dashboard")
    assert dash.status_code == 200
    d = dash.json()
    assert d["totals"] == {"pending": 1, "approved": 1, "rejected": 1, "total": 3}
    dept_map = {row["department"]: row for row in d["by_department"]}
    assert dept_map["CSE"]["approved"] == 1
    assert dept_map["ECE"]["pending"] == 1
    assert dept_map["ECE"]["rejected"] == 1

    # Create Skill -> AuditLog
    sk = client.post(
        "/api/faculty/skills",
        headers={"X-CSRF-Token": csrf},
        json={
            "name": "Rust",
            "category": "Languages",
            "suggested_project_template": "Build async HTTP proxy in Rust",
        },
    )
    assert sk.status_code == 201
    sk_id = sk.json()["id"]

    # Create Company + Role + Related edge -> AuditLogs
    comp = client.post(
        "/api/faculty/companies",
        headers={"X-CSRF-Token": csrf},
        json={"name": "Cloudflare", "industry": "Cloud Security", "website": "https://cloudflare.com"},
    )
    assert comp.status_code == 201
    comp_id = comp.json()["id"]

    role = client.post(
        "/api/faculty/roles",
        headers={"X-CSRF-Token": csrf},
        json={
            "company_id": comp_id,
            "title": "Systems Engineer",
            "domain": "Systems",
            "min_cgpa": 7.5,
            "max_backlogs": 0,
            "allowed_branches": ["CSE", "ECE"],
            "ctc_min_lpa": 24.0,
            "ctc_max_lpa": 32.0,
            "open_seats": 3,
            "required_skills": [{"skill_id": sk_id, "min_level": 4, "weight": 0.9}],
        },
    )
    assert role.status_code == 201
    new_role_id = role.json()["id"]

    rel = client.put(
        f"/api/faculty/roles/{new_role_id}/related",
        headers={"X-CSRF-Token": csrf},
        json={
            "edges": [
                {
                    "target_role_id": 2,
                    "relation_weight": 0.75,
                    "reason": "Strong overlap in networking and systems",
                }
            ]
        },
    )
    assert rel.status_code == 200
    assert rel.json()["related_roles"][0]["target_role_id"] == 2

    # Check AuditLog entries recorded for every CRUD change
    with Session() as db:
        actions = [a.action for a in db.scalars(select(AuditLog)).all()]
        assert "SKILL_CREATED" in actions
        assert "COMPANY_CREATED" in actions
        assert "ROLE_CREATED" in actions
        assert "RELATED_ROLES_UPDATED" in actions


def test_consented_import_validation_no_overwrite_and_limits(phase6_env):
    client, Session = phase6_env
    csrf = client.post(
        "/api/auth/faculty/login",
        json={"email": "fac6@placewise.edu", "password": "FacultyPass123!"},
    ).json()["csrf_token"]

    # 1. Rejected when consent_confirmed=false
    no_consent = client.post(
        "/api/faculty/placements/import",
        headers={"X-CSRF-Token": csrf},
        json={
            "consent_confirmed": False,
            "records": [],
        },
    )
    assert no_consent.status_code == 400

    # 2. CSV upload: 1 valid row, 1 bad CGPA row, 1 duplicate roll (must not overwrite!)
    csv_payload = (
        b"company_name,role_title,academic_year,branch,package_lpa,selected,cgpa,backlogs,skill_fit_score,skill_coverage,consent_given,student_roll_label,student_display_name\n"
        b"Cisco,Network Engineer,2026,ECE,19.5,true,8.9,0,0.85,0.9,true,22ECE777,Riya Nair\n"
        b"Cisco,Network Engineer,2026,ECE,19.5,true,12.5,0,0.85,0.9,true,22ECE778,Bad CGPA\n"
        b"=MALICIOUS_FORMULA_CORP,@SDE-Role,2025,CSE,25.0,true,9.1,0,0.9,0.9,true,22CSE001,Overwrite Attempt\n"
    )

    res = client.post(
        "/api/faculty/placements/import",
        headers={"X-CSRF-Token": csrf},
        data={"consent_confirmed": "true"},
        files={"file": ("import.csv", csv_payload, "text/csv")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["imported_count"] == 1
    assert body["rejected_count"] == 2
    reasons = " | ".join(r["reason"] for r in body["rejected_rows"])
    assert "cgpa must be between 0 and 10" in reasons
    assert "existing row not overwritten" in reasons

    # Verify original row was NOT overwritten
    with Session() as db:
        orig = db.scalar(
            select(PlacementRecord).where(PlacementRecord.student_roll_label == "22CSE001")
        )
        assert orig is not None
        assert orig.student_display_name == "Existing Consented"

    # 3. Row limit enforced (>1000 rows returns 422)
    too_many = [
        {
            "company_name": "Cisco",
            "role_title": "Network Engineer",
            "academic_year": 2026,
            "branch": "CSE",
            "package_lpa": 18,
            "selected": True,
            "cgpa": 8.0,
        }
        for _ in range(1001)
    ]
    over_limit = client.post(
        "/api/faculty/placements/import",
        headers={"X-CSRF-Token": csrf},
        json={"consent_confirmed": True, "records": too_many},
    )
    assert over_limit.status_code == 422


def test_csv_export_formula_injection_defense_and_no_pii(phase6_env):
    client, _ = phase6_env
    client.post(
        "/api/auth/faculty/login",
        json={"email": "fac6@placewise.edu", "password": "FacultyPass123!"},
    )

    exp_comp = client.get("/api/faculty/reports/export?group_by=company")
    assert exp_comp.status_code == 200
    assert "text/csv" in exp_comp.headers["content-type"]

    parsed_comp = list(csv.reader(io.StringIO(exp_comp.text)))
    headers_comp = parsed_comp[0]
    assert headers_comp[0] == "Company"
    # Ensure no PII columns or student identifiers exist
    joined = exp_comp.text.lower()
    for forbidden in ["email", "phone", "cgpa", "22cse001", "existing consented", "stu6a", "author"]:
        assert forbidden not in joined

    # Formula injection defense: leading = and + must be prefixed with '
    mal_row = next(r for r in parsed_comp[1:] if "MALICIOUS_FORMULA_CORP" in r[0])
    assert mal_row[0].startswith("'=")
    assert mal_row[1].startswith("'+")

    exp_role = client.get("/api/faculty/reports/export?group_by=role")
    assert exp_role.status_code == 200
    parsed_role = list(csv.reader(io.StringIO(exp_role.text)))
    mal_role_row = next(r for r in parsed_role[1:] if "SDE-Role" in r[1])
    assert mal_role_row[1].startswith("'@")
