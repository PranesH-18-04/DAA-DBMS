"""Tests for explainable 0-1 scoring, related-domain recommendations, feedback, and solver compatibility."""
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from core.algorithms.evaluator import ALGORITHMS, run_algorithm, validate
from core.config import SCORE_WEIGHTS
from core.feedback import generate_student_feedback
from core.scoring import compute_match_score
from db.database import load_instance_from_db, run_all_algorithms_and_persist
from etl.generator import write_raw_dataset
from etl.pipeline import run_etl


def _setup_db(tmp_path: Path) -> sqlite3.Connection:
    raw_dir = tmp_path / "raw"
    db_path = tmp_path / "scoring_test.db"
    write_raw_dataset(raw_dir=raw_dir, n_students=150, seed=42)
    conn, _ = run_etl(db_path=db_path, raw_dir=raw_dir)
    return conn


def test_score_weights_sum_to_one():
    assert abs(sum(SCORE_WEIGHTS.values()) - 1.0) < 1e-9


def test_ineligible_students_never_appear(tmp_path: Path):
    conn = _setup_db(tmp_path)
    try:
        # Pick an opening with a strict CGPA cutoff or branch restriction
        opening = conn.execute(
            "SELECT opening_id, min_cgpa, max_backlogs FROM opening WHERE min_cgpa >= 7.5 LIMIT 1"
        ).fetchone()
        oid = int(opening["opening_id"])
        inelig = conn.execute(
            "SELECT student_id FROM student WHERE cgpa < ? LIMIT 1",
            (opening["min_cgpa"],),
        ).fetchone()
        assert inelig is not None
        sid = int(inelig["student_id"])
        assert compute_match_score(conn, sid, oid) is None
    finally:
        conn.close()


def test_related_domain_recommendation_for_cyber_security_student(tmp_path: Path):
    conn = _setup_db(tmp_path)
    try:
        # Ensure we have a student interested ONLY in Cyber Security and an eligible opening in Network Engineering
        cyber_id = conn.execute("SELECT domain_id FROM domain WHERE domain_name = 'Cyber Security'").fetchone()[0]
        net_id = conn.execute("SELECT domain_id FROM domain WHERE domain_name = 'Network Engineering'").fetchone()[0]

        student = conn.execute("SELECT student_id, branch FROM student WHERE cgpa >= 8.5 AND backlogs = 0 LIMIT 1").fetchone()
        sid = int(student["student_id"])
        branch = student["branch"]
        conn.execute("DELETE FROM student_interest WHERE student_id = ?", (sid,))
        conn.execute("INSERT INTO student_interest(student_id, domain_id) VALUES (?, ?)", (sid, cyber_id))

        # Create a clean Network Engineering opening eligible for this student
        cur = conn.execute(
            "INSERT INTO opening(org_name, kind, title, capacity, min_cgpa, max_backlogs) "
            "VALUES ('NetGuard Test', 'PLACEMENT', 'Network Engineer', 2, 7.0, 0)"
        )
        oid = int(cur.lastrowid)
        conn.execute("INSERT INTO opening_branch(opening_id, branch) VALUES (?, ?)", (oid, branch))
        conn.execute("INSERT INTO opening_domain(opening_id, domain_id) VALUES (?, ?)", (oid, net_id))
        skill_id = conn.execute("SELECT skill_id FROM skill WHERE skill_name = 'networking'").fetchone()[0]
        conn.execute("INSERT INTO opening_skill(opening_id, skill_id, min_score) VALUES (?, ?, 50.0)", (oid, skill_id))
        conn.commit()

        res = compute_match_score(conn, sid, oid)
        assert res is not None
        assert res["is_related_domain"] is True
        assert res["breakdown"]["domain"] == 0.8
    finally:
        conn.close()


def test_feedback_lists_known_missing_skill(tmp_path: Path):
    conn = _setup_db(tmp_path)
    try:
        sid = int(conn.execute("SELECT student_id FROM student LIMIT 1").fetchone()[0])
        oid = int(conn.execute("SELECT opening_id FROM opening WHERE kind = 'PLACEMENT' LIMIT 1").fetchone()[0])
        # Pick a skill not currently required by oid, add it as required, and remove it from student_skill
        extra_skill = conn.execute(
            "SELECT skill_id, skill_name FROM skill WHERE skill_id NOT IN "
            "(SELECT skill_id FROM opening_skill WHERE opening_id = ?) LIMIT 1",
            (oid,),
        ).fetchone()
        sk_id = int(extra_skill["skill_id"])
        sk_name = extra_skill["skill_name"]
        conn.execute("DELETE FROM student_skill WHERE student_id = ? AND skill_id = ?", (sid, sk_id))
        conn.execute("INSERT INTO opening_skill(opening_id, skill_id, min_score) VALUES (?, ?, 60.0)", (oid, sk_id))
        conn.commit()

        fb = generate_student_feedback(conn, sid, opening_id=oid)
        assert fb is not None
        missing_names = [m["skill_name"] for m in fb["missing_skills"]]
        assert sk_name in missing_names
        assert any(ps["skill_name"] == sk_name for ps in fb["project_suggestions"])
        assert fb["score_uplift"]["projected_score"] >= fb["score_uplift"]["current_score"]
    finally:
        conn.close()


def test_solvers_return_valid_allocations_with_new_score(tmp_path: Path):
    conn = _setup_db(tmp_path)
    try:
        run_all_algorithms_and_persist(conn)
        for kind in ("PLACEMENT", "INTERNSHIP", "PROJECT"):
            inst = load_instance_from_db(conn, kind)
            for alg in ALGORITHMS:
                assign, _, _ = run_algorithm(inst, alg)
                validate(inst, assign)
                assert len(assign) > 0
    finally:
        conn.close()


def test_recommend_and_feedback_api_endpoints():
    with TestClient(app) as client:
        rec_s = client.get("/api/recommend/student/1")
        assert rec_s.status_code == 200
        body_s = rec_s.json()
        assert "recommendations" in body_s
        if body_s["recommendations"]:
            first = body_s["recommendations"][0]
            assert "breakdown" in first
            assert set(first["breakdown"]) == {"course_skill", "project", "domain", "cgpa"}

        rec_o = client.get("/api/recommend/opening/1")
        assert rec_o.status_code == 200
        assert "shortlist" in rec_o.json()

        fb = client.get("/api/feedback/student/1")
        assert fb.status_code == 200
        fb_body = fb.json()
        for key in (
            "missing_skills",
            "weak_courses",
            "project_suggestions",
            "eligibility_gaps",
            "related_roles",
            "score_uplift",
        ):
            assert key in fb_body
