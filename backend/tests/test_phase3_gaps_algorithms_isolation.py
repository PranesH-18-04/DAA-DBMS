import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.algorithms.inverted_index import SkillInvertedIndex
from app.algorithms.ranking_heap import top_k_ranked
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.models import (
    Company,
    RelatedRole,
    Role,
    RoleRequiredSkill,
    Skill,
    StudentCourseGrade,
    StudentProfile,
    StudentProject,
    StudentSkill,
    StudentTargetRole,
    User,
)
from app.db.session import get_db, run_with_db_retry
from app.main import app


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):
    return "TEXT"


@compiles(ARRAY, "sqlite")
def _compile_array_sqlite(element, compiler, **kw):
    return "TEXT"


_orig_array_bind = ARRAY.bind_processor
_orig_array_result = ARRAY.result_processor
_orig_jsonb_bind = JSONB.bind_processor
_orig_jsonb_result = JSONB.result_processor


def _sqlite_array_bind(self, dialect):
    if dialect.name == "sqlite":
        return lambda val: json.dumps(val) if val is not None else None
    return _orig_array_bind(self, dialect)


def _sqlite_array_result(self, dialect, coltype):
    if dialect.name == "sqlite":
        return lambda val: json.loads(val) if isinstance(val, str) else val
    return _orig_array_result(self, dialect, coltype)


def _sqlite_jsonb_bind(self, dialect):
    if dialect.name == "sqlite":
        return lambda val: json.dumps(val) if val is not None else None
    return _orig_jsonb_bind(self, dialect)


def _sqlite_jsonb_result(self, dialect, coltype):
    if dialect.name == "sqlite":
        return lambda val: json.loads(val) if isinstance(val, str) else val
    return _orig_jsonb_result(self, dialect, coltype)


ARRAY.bind_processor = _sqlite_array_bind
ARRAY.result_processor = _sqlite_array_result
JSONB.bind_processor = _sqlite_jsonb_bind
JSONB.result_processor = _sqlite_jsonb_result


@pytest.fixture()
def phase3_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    for tbl in [
        User.__table__,
        StudentProfile.__table__,
        Skill.__table__,
        StudentSkill.__table__,
        StudentCourseGrade.__table__,
        StudentProject.__table__,
        Company.__table__,
        Role.__table__,
        RoleRequiredSkill.__table__,
        RelatedRole.__table__,
        StudentTargetRole.__table__,
    ]:
        tbl.create(bind=engine)

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        s1 = Skill(id=1, name="Python", category="Languages", suggested_project_template="Build Python CLI")
        s2 = Skill(id=2, name="SQL & Relational DB", category="Data", suggested_project_template="Design 3NF DB")
        s3 = Skill(id=3, name="Network Security", category="Security", suggested_project_template="Configure firewall lab")
        s4 = Skill(id=4, name="Docker & Linux", category="DevOps", suggested_project_template="Containerize API")
        db.add_all([s1, s2, s3, s4])
        db.flush()

        c1 = Company(id=1, name="CrowdStrike", industry="Cybersecurity", is_sample=True)
        c2 = Company(id=2, name="Cisco", industry="Networking", is_sample=True)
        db.add_all([c1, c2])
        db.flush()

        # Role 1: Cyber Security Analyst (requires Python 3, Network Security 4)
        r1 = Role(
            id=1,
            company_id=1,
            title="Cyber Security Analyst",
            domain="Cybersecurity",
            min_cgpa=7.5,
            max_backlogs=0,
            allowed_branches=["CSE", "IT"],
            ctc_min_lpa=18.0,
            ctc_max_lpa=24.0,
            open_seats=4,
            is_sample=True,
        )
        # Role 2: Network Security Engineer (related to Role 1)
        r2 = Role(
            id=2,
            company_id=2,
            title="Network Security Engineer",
            domain="Networking",
            min_cgpa=6.8,
            max_backlogs=1,
            allowed_branches=["CSE", "ECE", "IT"],
            ctc_min_lpa=15.0,
            ctc_max_lpa=20.0,
            open_seats=6,
            is_sample=True,
        )
        # Role 3: General Trainee (no required skills edge case)
        r3 = Role(
            id=3,
            company_id=2,
            title="Graduate Trainee",
            domain="General",
            min_cgpa=6.0,
            max_backlogs=2,
            allowed_branches=["CSE", "ECE", "ME"],
            ctc_min_lpa=10.0,
            ctc_max_lpa=12.0,
            open_seats=10,
            is_sample=True,
        )
        db.add_all([r1, r2, r3])
        db.flush()

        db.add_all(
            [
                RoleRequiredSkill(role_id=1, skill_id=1, min_level=3, weight=0.4),
                RoleRequiredSkill(role_id=1, skill_id=3, min_level=4, weight=0.6),
                RoleRequiredSkill(role_id=2, skill_id=3, min_level=4, weight=0.5),
                RoleRequiredSkill(role_id=2, skill_id=4, min_level=3, weight=0.5),
            ]
        )
        db.add(
            RelatedRole(
                source_role_id=1,
                target_role_id=2,
                relation_weight=0.88,
                reason="Strong overlap in network defense.",
            )
        )

        # Student A: CSE, CGPA 7.2 (below r1 7.5), backlogs 1 (above r1 0), partial Python (2), missing Network Security (0), weak Python course
        u_a = User(
            id=uuid.uuid4(),
            email="student_a@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student A",
            is_active=True,
        )
        # Student B: CSE, CGPA 9.1, 0 backlogs, meets all r1 skills (Python 5, Network Security 4)
        u_b = User(
            id=uuid.uuid4(),
            email="student_b@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student B",
            is_active=True,
        )
        # Student C: ME, CGPA 8.5, NO skills at all
        u_c = User(
            id=uuid.uuid4(),
            email="student_c@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student C",
            is_active=True,
        )
        db.add_all([u_a, u_b, u_c])
        db.flush()

        p_a = StudentProfile(
            id=uuid.uuid4(),
            user_id=u_a.id,
            roll_number="22CSE001",
            branch="CSE",
            graduation_year=2026,
            cgpa=7.2,
            active_backlogs=1,
            interests=["Cybersecurity"],
        )
        p_b = StudentProfile(
            id=uuid.uuid4(),
            user_id=u_b.id,
            roll_number="22CSE002",
            branch="CSE",
            graduation_year=2026,
            cgpa=9.1,
            active_backlogs=0,
            interests=["Cybersecurity"],
        )
        p_c = StudentProfile(
            id=uuid.uuid4(),
            user_id=u_c.id,
            roll_number="22ME003",
            branch="ME",
            graduation_year=2026,
            cgpa=8.5,
            active_backlogs=0,
            interests=[],
        )
        db.add_all([p_a, p_b, p_c])
        db.flush()

        db.add_all(
            [
                StudentSkill(student_id=p_a.id, skill_id=1, level=2),
                StudentCourseGrade(
                    student_id=p_a.id,
                    course_code="CS101",
                    course_name="Intro Python",
                    related_skill_id=1,
                    grade_points=6.4,
                ),
                StudentTargetRole(student_id=p_a.id, role_id=1),
                StudentSkill(student_id=p_b.id, skill_id=1, level=5),
                StudentSkill(student_id=p_b.id, skill_id=3, level=4),
                StudentTargetRole(student_id=p_b.id, role_id=1),
                StudentTargetRole(student_id=p_c.id, role_id=1),
                StudentTargetRole(student_id=p_c.id, role_id=3),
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
        yield TestClient(app), engine, Session
    finally:
        app.dependency_overrides.clear()


def test_db_retry_recovers_on_transient_disconnect_and_stops_after_one_retry():
    class FakeSession:
        def __init__(self):
            self.rolled_back = False
            self.closed = False

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    sessions = [FakeSession(), FakeSession()]
    calls = {"n": 0}

    def factory():
        return sessions[calls["n"]]

    def flaky_op(db):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OperationalError("SELECT 1", {}, Exception("server closed the connection unexpectedly"))
        return "ok-after-retry"

    result = run_with_db_retry(flaky_op, session_factory=factory)
    assert result == "ok-after-retry"
    assert calls["n"] == 2
    assert sessions[0].rolled_back is True
    assert sessions[0].closed is True
    assert sessions[1].closed is True

    # Two consecutive transient errors must raise instead of looping forever
    fail_sessions = [FakeSession(), FakeSession()]
    idx = {"i": 0}

    def always_drops(db):
        idx["i"] += 1
        raise OperationalError("SELECT 1", {}, Exception("ECONNRESET"))

    with pytest.raises(OperationalError):
        run_with_db_retry(always_drops, session_factory=lambda: fail_sessions[idx["i"]])
    assert idx["i"] == 2


def test_inverted_index_and_ranking_heap_edge_cases():
    idx = SkillInvertedIndex.from_requirements(
        [
            (10, 1, "Python", 3, 0.4),
            (10, 2, "SQL", 4, 0.6),
            (20, 1, "Python", 4, 0.5),
            (30, 3, "Linux", 3, 1.0),
        ]
    )
    assert len(idx.lookup_by_skill_name("python")) == 2
    assert idx.lookup_by_skill_name("nonexistent") == []
    scores = idx.score_roles_for_student_skills({1: 4, 2: 2})
    assert abs(scores[10] - (0.4 * 1.0 + 0.6 * 0.5)) < 1e-6
    assert abs(scores[20] - 0.5) < 1e-6
    assert 30 not in scores

    # Ranking heap: empty, k <= 0, k > n, and tie-breaking
    assert top_k_ranked([], 5, key=lambda x: x[1]) == []
    assert top_k_ranked([("a", 1.0)], 0, key=lambda x: x[1]) == []
    assert top_k_ranked([("b", 0.5), ("a", 0.9)], 10, key=lambda x: x[1]) == [("a", 0.9), ("b", 0.5)]

    tied = [
        {"id": 3, "score": 0.8},
        {"id": 1, "score": 0.8},
        {"id": 2, "score": 0.9},
        {"id": 4, "score": 0.5},
    ]
    top2 = top_k_ranked(tied, 2, key=lambda r: r["score"], tie_breaker=lambda r: r["id"])
    assert [r["id"] for r in top2] == [2, 1]


def test_student_isolation_and_server_derived_identity(phase3_env):
    client, _, Session = phase3_env

    # Login as Student A
    login_a = client.post(
        "/api/auth/student/login",
        json={"email": "student_a@placewise.edu", "password": "StudentPass123!"},
    )
    assert login_a.status_code == 200
    csrf_a = login_a.json()["csrf_token"]

    # Attempting to pass another student's ID in profile update only edits Student A
    with Session() as db:
        stu_b = db.query(StudentProfile).filter(StudentProfile.roll_number == "22CSE002").one()
        stu_b_id = str(stu_b.id)
        stu_b_cgpa_before = stu_b.cgpa

    upd = client.put(
        "/api/student/profile",
        headers={"X-CSRF-Token": csrf_a},
        json={
            "student_id": stu_b_id,
            "branch": "CSE",
            "graduation_year": 2026,
            "cgpa": 7.9,
            "active_backlogs": 0,
            "interests": ["Backend"],
            "skills": [{"skill_id": 1, "level": 4}],
            "course_grades": [],
            "projects": [{"title": "API Lab", "summary": "Built FastAPI service", "tech_tags": ["Python"]}],
        },
    )
    assert upd.status_code == 200
    assert upd.json()["profile"]["roll_number"] == "22CSE001"
    assert upd.json()["profile"]["cgpa"] == 7.9

    with Session() as db:
        stu_b_after = db.query(StudentProfile).filter(StudentProfile.roll_number == "22CSE002").one()
        assert stu_b_after.cgpa == stu_b_cgpa_before

    # Login as Student B and verify Student B sees only Student B's own targets/profile
    login_b = client.post(
        "/api/auth/student/login",
        json={"email": "student_b@placewise.edu", "password": "StudentPass123!"},
    )
    assert login_b.status_code == 200
    csrf_b = login_b.json()["csrf_token"]
    client.delete("/api/student/targets/1", headers={"X-CSRF-Token": csrf_b})

    targets_b = client.get("/api/student/targets").json()["targets"]
    assert targets_b == []

    # Re-login Student A -> Student A's target role 1 is untouched by Student B
    client.post(
        "/api/auth/student/login",
        json={"email": "student_a@placewise.edu", "password": "StudentPass123!"},
    )
    targets_a = client.get("/api/student/targets").json()["targets"]
    assert [t["role_id"] for t in targets_a] == [1]


def test_profile_and_target_validation_returns_clear_422(phase3_env):
    client, _, _ = phase3_env
    login = client.post(
        "/api/auth/student/login",
        json={"email": "student_a@placewise.edu", "password": "StudentPass123!"},
    )
    csrf = login.json()["csrf_token"]
    base_payload = {
        "branch": "CSE",
        "graduation_year": 2026,
        "cgpa": 8.0,
        "active_backlogs": 0,
        "interests": [],
        "skills": [{"skill_id": 1, "level": 3}],
        "course_grades": [],
        "projects": [],
    }

    # Invalid CGPA
    r_cgpa = client.put("/api/student/profile", headers={"X-CSRF-Token": csrf}, json={**base_payload, "cgpa": 10.5})
    assert r_cgpa.status_code == 422

    # Negative backlogs
    r_bl = client.put("/api/student/profile", headers={"X-CSRF-Token": csrf}, json={**base_payload, "active_backlogs": -1})
    assert r_bl.status_code == 422

    # Skill level out of 1..5
    r_lvl = client.put(
        "/api/student/profile",
        headers={"X-CSRF-Token": csrf},
        json={**base_payload, "skills": [{"skill_id": 1, "level": 6}]},
    )
    assert r_lvl.status_code == 422

    # Unknown skill_id
    r_sk = client.put(
        "/api/student/profile",
        headers={"X-CSRF-Token": csrf},
        json={**base_payload, "skills": [{"skill_id": 999, "level": 3}]},
    )
    assert r_sk.status_code == 422
    assert "Unknown skill_id" in r_sk.json()["detail"]

    # Unknown related_skill_id in course_grades
    r_cg = client.put(
        "/api/student/profile",
        headers={"X-CSRF-Token": csrf},
        json={
            **base_payload,
            "course_grades": [
                {"course_code": "CS201", "course_name": "DB", "related_skill_id": 999, "grade_points": 8.0}
            ],
        },
    )
    assert r_cg.status_code == 422
    assert "Unknown related_skill_id" in r_cg.json()["detail"]

    # Unknown tech_tag in projects
    r_tag = client.put(
        "/api/student/profile",
        headers={"X-CSRF-Token": csrf},
        json={
            **base_payload,
            "projects": [{"title": "My Project", "summary": "Some summary", "tech_tags": ["FakeTech"]}],
        },
    )
    assert r_tag.status_code == 422
    assert "FakeTech" in r_tag.json()["detail"]

    # Unknown role_id on target add and gap inspect
    assert client.post("/api/student/targets/999", headers={"X-CSRF-Token": csrf}).status_code == 422
    assert client.get("/api/student/skill-gaps?role_id=999").status_code == 422


def test_gap_engine_details_edge_cases_and_no_n_plus_one(phase3_env):
    client, engine, _ = phase3_env

    # 1. Student A: ineligible (CGPA + backlogs), missing skill, partial deficit, weak course, projects, related role, and query count check
    client.post(
        "/api/auth/student/login",
        json={"email": "student_a@placewise.edu", "password": "StudentPass123!"},
    )
    queries = []

    def count_sql(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            queries.append(statement)

    event.listen(engine, "before_cursor_execute", count_sql)
    try:
        resp_a = client.get("/api/student/skill-gaps")
    finally:
        event.remove(engine, "before_cursor_execute", count_sql)

    assert resp_a.status_code == 200
    # Bound SQL SELECT queries (no per-role N+1 loop; fixed eager loads <= 10)
    assert len(queries) <= 10
    data_a = resp_a.json()
    gap_a = data_a["target_gaps"][0]
    assert gap_a["eligible"] is False
    assert len(gap_a["eligibility_reasons"]) == 2
    assert [m["skill_name"] for m in gap_a["missing_skills"]] == ["Network Security"]
    assert [p["skill_name"] for p in gap_a["partial_deficits"]] == ["Python"]
    assert len(gap_a["weak_courses"]) == 1
    assert gap_a["weak_courses"][0]["course_code"] == "CS101"
    assert len(gap_a["suggested_projects"]) == 2
    assert gap_a["related_roles"][0]["title"] == "Network Security Engineer"
    assert gap_a["related_roles"][0]["relation_weight"] == 0.88
    assert len(data_a["top_recommended_roles"]) == 3

    # 2. Student B: already meets everything
    client.post(
        "/api/auth/student/login",
        json={"email": "student_b@placewise.edu", "password": "StudentPass123!"},
    )
    gap_b = client.get("/api/student/skill-gaps").json()["target_gaps"][0]
    assert gap_b["eligible"] is True
    assert gap_b["all_requirements_met"] is True
    assert gap_b["skill_coverage"] == 1.0
    assert gap_b["missing_skills"] == []
    assert gap_b["partial_deficits"] == []

    # 3. Student C: no skills at all + role with no required skills + disallowed branch
    client.post(
        "/api/auth/student/login",
        json={"email": "student_c@placewise.edu", "password": "StudentPass123!"},
    )
    gaps_c = {g["role_id"]: g for g in client.get("/api/student/skill-gaps").json()["target_gaps"]}
    # Role 1 (requires Python & Network Security, branch CSE/IT only)
    assert gaps_c[1]["eligible"] is False
    assert any("Branch ME" in r for r in gaps_c[1]["eligibility_reasons"])
    assert gaps_c[1]["skill_coverage"] == 0.0
    assert len(gaps_c[1]["missing_skills"]) == 2
    # Role 3 (no required skills, ME allowed)
    assert gaps_c[3]["eligible"] is True
    assert gaps_c[3]["skill_coverage"] == 1.0
    assert gaps_c[3]["all_requirements_met"] is True
