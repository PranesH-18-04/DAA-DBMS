import itertools
import json
import random
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.algorithms.mcmf_allocator import CandidateEdge, solve_mcmf_allocation
from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.db.models import (
    Company,
    PlacementRecord,
    Role,
    RoleRequiredSkill,
    Skill,
    StudentCourseGrade,
    StudentProfile,
    StudentProject,
    StudentSkill,
    User,
)
from app.db.session import get_db
from app.main import app
from app.ml.features import compute_fit_and_coverage, extract_features_from_snapshot
from app.ml.selection_model import (
    GlobalSelectionModel,
    HistoricalSample,
    _compute_role_difficulty_loo,
)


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
def phase4_env():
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
        PlacementRecord.__table__,
    ]:
        tbl.create(bind=engine)

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    rng = random.Random(99)
    with Session() as db:
        s1 = Skill(id=1, name="Python", category="Languages", suggested_project_template="Build CLI")
        s2 = Skill(id=2, name="SQL & Relational DB", category="Data", suggested_project_template="Design DB")
        s3 = Skill(id=3, name="System Design", category="Systems", suggested_project_template="Design cache")
        db.add_all([s1, s2, s3])
        db.flush()

        c1 = Company(id=1, name="Atlassian", industry="Software", is_sample=True)
        c2 = Company(id=2, name="Razorpay", industry="FinTech", is_sample=True)
        db.add_all([c1, c2])
        db.flush()

        # Role 1: eligible for student (min_cgpa=7.0, CSE)
        r1 = Role(
            id=1,
            company_id=1,
            title="Software Engineer",
            domain="Backend",
            min_cgpa=7.0,
            max_backlogs=0,
            allowed_branches=["CSE", "IT"],
            ctc_min_lpa=28.0,
            ctc_max_lpa=34.0,
            open_seats=2,
            is_sample=True,
        )
        # Role 2: ineligible for student (min_cgpa=9.5)
        r2 = Role(
            id=2,
            company_id=2,
            title="Principal Fellow",
            domain="Backend",
            min_cgpa=9.5,
            max_backlogs=0,
            allowed_branches=["CSE"],
            ctc_min_lpa=40.0,
            ctc_max_lpa=45.0,
            open_seats=1,
            is_sample=True,
        )
        db.add_all([r1, r2])
        db.flush()

        db.add_all(
            [
                RoleRequiredSkill(role_id=1, skill_id=1, min_level=4, weight=0.4),
                RoleRequiredSkill(role_id=1, skill_id=2, min_level=4, weight=0.4),
                RoleRequiredSkill(role_id=1, skill_id=3, min_level=3, weight=0.2),
                RoleRequiredSkill(role_id=2, skill_id=1, min_level=5, weight=1.0),
            ]
        )

        fac = User(
            id=uuid.uuid4(),
            email="fac4@placewise.edu",
            password_hash=hash_password("FacultyPass123!"),
            role="faculty",
            full_name="Faculty 4",
            is_active=True,
        )
        stu1 = User(
            id=uuid.uuid4(),
            email="stu4@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student 4",
            is_active=True,
        )
        stu2 = User(
            id=uuid.uuid4(),
            email="stu5@placewise.edu",
            password_hash=hash_password("StudentPass123!"),
            role="student",
            full_name="Student 5",
            is_active=True,
        )
        db.add_all([fac, stu1, stu2])
        db.flush()

        p1 = StudentProfile(
            id=uuid.uuid4(),
            user_id=stu1.id,
            roll_number="22CSE101",
            branch="CSE",
            graduation_year=2026,
            cgpa=8.4,
            active_backlogs=0,
            interests=["Backend"],
        )
        p2 = StudentProfile(
            id=uuid.uuid4(),
            user_id=stu2.id,
            roll_number="22CSE102",
            branch="CSE",
            graduation_year=2026,
            cgpa=8.9,
            active_backlogs=0,
            interests=["Backend"],
        )
        db.add_all([p1, p2])
        db.flush()

        # Student 1 has Python=4, missing SQL (0), partial System Design (1)
        db.add_all(
            [
                StudentSkill(student_id=p1.id, skill_id=1, level=4),
                StudentSkill(student_id=p1.id, skill_id=3, level=1),
                StudentCourseGrade(
                    student_id=p1.id,
                    course_code="CS301",
                    course_name="DBMS",
                    related_skill_id=2,
                    grade_points=8.5,
                ),
                StudentProject(
                    student_id=p1.id,
                    title="API Service",
                    summary="Built Python API",
                    tech_tags=["Python"],
                ),
                StudentSkill(student_id=p2.id, skill_id=1, level=5),
                StudentSkill(student_id=p2.id, skill_id=2, level=5),
                StudentSkill(student_id=p2.id, skill_id=3, level=4),
            ]
        )

        # Seed 120 balanced historical records so global LogisticRegression triggers
        for i in range(120):
            selected = i < 78  # 65% selected, 35% unselected
            fit = rng.uniform(0.68, 0.96) if selected else rng.uniform(0.25, 0.62)
            cov = rng.uniform(0.70, 1.00) if selected else rng.uniform(0.25, 0.65)
            cgpa = rng.uniform(7.5, 9.5) if selected else rng.uniform(6.0, 7.8)
            db.add(
                PlacementRecord(
                    company_id=1 if i % 2 == 0 else 2,
                    role_id=1 if i % 2 == 0 else 2,
                    academic_year=2025,
                    branch="CSE",
                    package_lpa=28.0,
                    selected=selected,
                    feature_snapshot={
                        "cgpa": round(cgpa, 2),
                        "backlogs": 0,
                        "branch": "CSE",
                        "skill_fit_score": round(fit, 4),
                        "skill_coverage": round(cov, 4),
                    },
                    is_sample=True,
                )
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


def test_shared_feature_function_identical_in_training_serving_and_what_if(phase4_env):
    client, _ = phase4_env

    # 1. Direct training snapshot extraction via shared compute_fit_and_coverage
    raw_snapshot = {
        "cgpa": 8.4,
        "interests": ["Backend"],
        "student_skill_map": {1: 4, 3: 1},
        "courses_by_skill": {2: [8.5]},
        "project_tech_tags": ["Python"],
    }
    role_reqs = [(1, "Python", 4, 0.4), (2, "SQL & Relational DB", 4, 0.4), (3, "System Design", 3, 0.2)]
    tr_fit, tr_cov, tr_cgpa_norm = extract_features_from_snapshot(
        raw_snapshot,
        role_domain="Backend",
        role_requirements=role_reqs,
    )
    direct = compute_fit_and_coverage(
        cgpa=8.4,
        interests=["Backend"],
        student_skill_map={1: 4, 3: 1},
        courses_by_skill={2: [8.5]},
        project_tech_tags=["Python"],
        role_domain="Backend",
        role_requirements=role_reqs,
    )
    assert (tr_fit, tr_cov, tr_cgpa_norm) == (
        direct.skill_fit_score,
        direct.skill_coverage,
        direct.cgpa_norm,
    )

    # 2. Live prediction endpoint for stu4 gives exact same skill_fit_score and skill_coverage
    login = client.post(
        "/api/auth/student/login",
        json={"email": "stu4@placewise.edu", "password": "StudentPass123!"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    chances = client.get("/api/student/chances").json()
    role1_pred = next(c for c in chances["ranked_chances"] if c["role_id"] == 1)
    assert role1_pred["skill_fit_score"] == direct.skill_fit_score
    assert role1_pred["skill_coverage"] == direct.skill_coverage

    # 3. What-if on already-met skill Python (level 4 == min_level 4) matches baseline probability identically
    wif_same = client.post(
        "/api/student/chances/what-if",
        headers={"X-CSRF-Token": csrf},
        json={"role_id": 1, "skill_id": 1, "target_level": 4},
    ).json()
    assert wif_same["baseline_probability"] == role1_pred["probability"]
    assert wif_same["simulated_probability"] == role1_pred["probability"]


def test_leave_one_out_role_difficulty_and_model_guard_fallback():
    # Leave-one-out: changing row 0's own selected label must NOT change row 0's own LOO difficulty
    base_samples = [
        HistoricalSample(role_id=1, selected=True, skill_fit_score=0.8, skill_coverage=0.8, cgpa_norm=0.85),
        HistoricalSample(role_id=1, selected=False, skill_fit_score=0.4, skill_coverage=0.4, cgpa_norm=0.70),
        HistoricalSample(role_id=1, selected=True, skill_fit_score=0.9, skill_coverage=0.9, cgpa_norm=0.90),
        HistoricalSample(role_id=2, selected=False, skill_fit_score=0.5, skill_coverage=0.5, cgpa_norm=0.72),
    ]
    flipped_samples = [
        HistoricalSample(role_id=1, selected=False, skill_fit_score=0.8, skill_coverage=0.8, cgpa_norm=0.85),
        *base_samples[1:],
    ]
    loo_a, _, _ = _compute_role_difficulty_loo(base_samples)
    loo_b, _, _ = _compute_role_difficulty_loo(flipped_samples)
    assert loo_a[0] == loo_b[0]

    # Guard 1: N < 100 -> fit_score_fallback
    thin_model = GlobalSelectionModel.train_from_samples(base_samples * 10)  # 40 < 100
    assert thin_model.model_mode == "fit_score_fallback"
    assert thin_model.cv_roc_auc is None
    assert thin_model.cv_brier_score is None

    # Guard 2: N >= 100 but single class -> fit_score_fallback (never crashes)
    single_class = [
        HistoricalSample(role_id=1, selected=True, skill_fit_score=0.8, skill_coverage=0.8, cgpa_norm=0.85)
        for _ in range(120)
    ]
    sc_model = GlobalSelectionModel.train_from_samples(single_class)
    assert sc_model.model_mode == "fit_score_fallback"
    assert sc_model.cv_roc_auc is None

    # Full path: N >= 100 with both classes -> global_logistic_regression + honest CV metrics
    rng = random.Random(7)
    full_samples = []
    for i in range(120):
        sel = i < 75
        fit = rng.uniform(0.65, 0.95) if sel else rng.uniform(0.25, 0.60)
        full_samples.append(
            HistoricalSample(
                role_id=1 + (i % 3),
                selected=sel,
                skill_fit_score=fit,
                skill_coverage=fit,
                cgpa_norm=0.85 if sel else 0.70,
            )
        )
    full_model = GlobalSelectionModel.train_from_samples(full_samples)
    assert full_model.model_mode == "global_logistic_regression"
    assert full_model.cv_roc_auc is not None and full_model.cv_roc_auc > 0.75
    assert full_model.cv_brier_score is not None and full_model.cv_brier_score < 0.25


def test_student_chances_ineligible_zero_and_pure_what_if(phase4_env):
    client, Session = phase4_env

    login = client.post(
        "/api/auth/student/login",
        json={"email": "stu4@placewise.edu", "password": "StudentPass123!"},
    )
    csrf = login.json()["csrf_token"]

    resp = client.get("/api/student/chances")
    assert resp.status_code == 200
    data = resp.json()
    assert data["model_mode"] == "global_logistic_regression"
    assert data["estimate_notice"] == "Estimate, not a guarantee"

    by_role = {r["role_id"]: r for r in data["ranked_chances"]}
    # Role 1 (eligible): positive probability and ranked ahead of ineligible Role 2
    assert data["ranked_chances"][0]["role_id"] == 1
    assert by_role[1]["eligible"] is True
    assert by_role[1]["probability"] > 0.0

    # Role 2 (ineligible due to min_cgpa=9.5): strictly 0 chance with exact reasons
    assert by_role[2]["eligible"] is False
    assert by_role[2]["probability"] == 0.0
    assert by_role[2]["chance_pct"] == 0.0
    assert any("9.50" in reason for reason in by_role[2]["eligibility_reasons"])

    # What-if raising missing SQL skill (skill_id=2) to required level -> B >= A, and DB unchanged
    with Session() as db:
        skills_before = db.query(StudentSkill).count()

    wif = client.post(
        "/api/student/chances/what-if",
        headers={"X-CSRF-Token": csrf},
        json={"role_id": 1, "skill_id": 2},
    )
    assert wif.status_code == 200
    w_data = wif.json()
    assert w_data["current_level"] == 0
    assert w_data["simulated_level"] == 4
    assert w_data["simulated_chance_pct"] >= w_data["baseline_chance_pct"]

    with Session() as db:
        skills_after = db.query(StudentSkill).count()
        assert skills_after == skills_before


def _brute_force_max_utility(n_students: int, seat_caps: list[int], eligible_probs: dict[tuple[int, int], float]):
    """Exact exhaustive optimum over small bipartite matching instances for verification."""
    best_count = -1
    best_util = -1.0

    def dfs(s_idx: int, rem_caps: list[int], cur_count: int, cur_util: float):
        nonlocal best_count, best_util
        if s_idx == n_students:
            if cur_count > best_count or (cur_count == best_count and cur_util > best_util + 1e-9):
                best_count = cur_count
                best_util = cur_util
            return
        # Option 1: assign student to an eligible role with remaining capacity
        for r_idx, cap in enumerate(rem_caps):
            if cap > 0 and (s_idx, r_idx) in eligible_probs:
                rem_caps[r_idx] -= 1
                dfs(s_idx + 1, rem_caps, cur_count + 1, cur_util + eligible_probs[(s_idx, r_idx)])
                rem_caps[r_idx] += 1
        # Option 2: leave student unplaced
        dfs(s_idx + 1, rem_caps, cur_count, cur_util)

    dfs(0, list(seat_caps), 0, 0.0)
    return best_count, round(best_util, 4)


def test_mcmf_allocator_matches_brute_force_and_handles_edge_cases():
    # Edge case 1: Zero eligible students
    res_empty = solve_mcmf_allocation(
        students=[],
        roles=[{"role_id": 1, "open_seats": 3}],
        eligible_edges=[],
    )
    assert res_empty["total_matched"] == 0
    assert res_empty["total_utility"] == 0.0

    # Edge case 2: Zero seats across all roles
    res_zero_seats = solve_mcmf_allocation(
        students=[{"roll_number": "S1"}],
        roles=[{"role_id": 1, "open_seats": 0}],
        eligible_edges=[CandidateEdge(student_idx=0, role_idx=0, probability=0.9)],
    )
    assert res_zero_seats["total_matched"] == 0
    assert len(res_zero_seats["unplaced_students"]) == 1

    # Random small bipartite instances compared against exact brute-force optimum
    rng = random.Random(123)
    for _ in range(10):
        n_stu = 5
        n_roles = 3
        caps = [rng.randint(0, 2) for _ in range(n_roles)]
        students = [{"roll_number": f"R{i}"} for i in range(n_stu)]
        roles = [{"role_id": j + 1, "open_seats": caps[j]} for j in range(n_roles)]
        edges: list[CandidateEdge] = []
        prob_map: dict[tuple[int, int], float] = {}
        for i, j in itertools.product(range(n_stu), range(n_roles)):
            if rng.random() < 0.65:
                p = round(rng.uniform(0.2, 0.95), 4)
                edges.append(CandidateEdge(student_idx=i, role_idx=j, probability=p))
                prob_map[(i, j)] = p

        mcmf = solve_mcmf_allocation(students=students, roles=roles, eligible_edges=edges)
        bf_count, bf_util = _brute_force_max_utility(n_stu, caps, prob_map)

        assert mcmf["total_matched"] == bf_count
        assert abs(mcmf["total_utility"] - bf_util) < 1e-3

        # Verify capacities and eligibility invariant
        role_counts = {j + 1: 0 for j in range(n_roles)}
        for m in mcmf["matched_pairs"]:
            s_idx = int(m["student"]["roll_number"][1:])
            r_idx = m["role"]["role_id"] - 1
            assert (s_idx, r_idx) in prob_map
            role_counts[m["role"]["role_id"]] += 1
        for j, cap in enumerate(caps):
            assert role_counts[j + 1] <= cap


def test_faculty_metrics_and_mcmf_simulator_pure_and_role_protected(phase4_env):
    client, Session = phase4_env

    # Student token forbidden on faculty Phase 4 endpoints
    stu_login = client.post(
        "/api/auth/student/login",
        json={"email": "stu4@placewise.edu", "password": "StudentPass123!"},
    )
    stu_csrf = stu_login.json()["csrf_token"]
    assert client.get("/api/faculty/model/metrics").status_code == 403
    assert (
        client.post(
            "/api/faculty/simulator/allocate",
            headers={"X-CSRF-Token": stu_csrf},
            json={"seat_overrides": {}},
        ).status_code
        == 403
    )

    # Faculty login
    fac_login = client.post(
        "/api/auth/faculty/login",
        json={"email": "fac4@placewise.edu", "password": "FacultyPass123!"},
    )
    assert fac_login.status_code == 200
    fac_csrf = fac_login.json()["csrf_token"]

    metrics = client.get("/api/faculty/model/metrics").json()
    assert metrics["model_mode"] == "global_logistic_regression"
    assert metrics["total_records"] == 120
    assert metrics["cv_roc_auc"] is not None
    assert metrics["cv_brier_score"] is not None
    assert "illustrative" in metrics["illustrative_notice"].lower()

    with Session() as db:
        rec_count_before = db.query(PlacementRecord).count()
        role1_seats_before = db.get(Role, 1).open_seats

    # Simulate with override {1: 1} (only 1 seat in Role 1, Role 2 has min_cgpa 9.5 so neither student eligible!)
    sim = client.post(
        "/api/faculty/simulator/allocate",
        headers={"X-CSRF-Token": fac_csrf},
        json={"seat_overrides": {"1": 1}},
    )
    assert sim.status_code == 200
    sim_data = sim.json()
    assert sim_data["total_matched"] == 1
    assert len(sim_data["unplaced_students"]) == 1
    assert "no placement records" in sim_data["simulation_only_notice"].lower()
    # Neither stu4 (8.4) nor stu5 (8.9) is eligible for Role 2 (min_cgpa 9.5)
    assert all(m["role"]["role_id"] != 2 for m in sim_data["matched_pairs"])

    # Verify DB untouched after simulation
    with Session() as db:
        assert db.query(PlacementRecord).count() == rec_count_before
        assert db.get(Role, 1).open_seats == role1_seats_before


def test_eligible_roles_always_ranked_before_ineligible_roles(phase4_env):
    """Even when an ineligible role has a smaller role_id (1 vs 2), eligible roles appear first."""
    client, Session = phase4_env

    # Make Role 1 require CGPA 9.5 (ineligible for stu4=8.4) and Role 2 require CGPA 7.0 (eligible for stu4=8.4)
    with Session() as db:
        r1 = db.get(Role, 1)
        r2 = db.get(Role, 2)
        r1.min_cgpa = 9.5
        r2.min_cgpa = 7.0
        db.commit()

    login = client.post(
        "/api/auth/student/login",
        json={"email": "stu4@placewise.edu", "password": "StudentPass123!"},
    )
    assert login.status_code == 200
    ranked = client.get("/api/student/chances").json()["ranked_chances"]
    assert len(ranked) == 2
    assert ranked[0]["role_id"] == 2
    assert ranked[0]["eligible"] is True
    assert ranked[0]["probability"] > 0.0
    assert ranked[1]["role_id"] == 1
    assert ranked[1]["eligible"] is False
    assert ranked[1]["probability"] == 0.0
    assert ranked[1]["chance_pct"] == 0.0
    assert len(ranked[1]["eligibility_reasons"]) >= 1
