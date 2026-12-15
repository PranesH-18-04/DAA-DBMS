"""Explainable 0-1 matching score computation and eligibility checks."""
import sqlite3
from typing import Any

from core.config import SCORE_WEIGHTS


def check_eligibility(
    conn: sqlite3.Connection,
    student_id: int,
    opening_id: int,
) -> tuple[bool, dict[str, Any]]:
    """Verify CGPA, backlogs, and branch eligibility for a (student, opening) pair."""
    student = conn.execute(
        "SELECT student_id, branch, cgpa, backlogs FROM student WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    opening = conn.execute(
        "SELECT opening_id, min_cgpa, max_backlogs FROM opening WHERE opening_id = ?",
        (opening_id,),
    ).fetchone()
    if not student or not opening:
        return False, {"cgpa_gap": None, "backlog_gap": None, "branch_allowed": False}

    allowed_branches = {
        r["branch"]
        for r in conn.execute(
            "SELECT branch FROM opening_branch WHERE opening_id = ?",
            (opening_id,),
        ).fetchall()
    }
    cgpa_gap = round(float(opening["min_cgpa"]) - float(student["cgpa"]), 2)
    backlog_gap = int(student["backlogs"]) - int(opening["max_backlogs"])
    branch_allowed = student["branch"] in allowed_branches

    eligible = (cgpa_gap <= 0.0) and (backlog_gap <= 0) and branch_allowed
    return eligible, {
        "cgpa_gap": max(0.0, cgpa_gap),
        "backlog_gap": max(0, backlog_gap),
        "branch_allowed": branch_allowed,
        "student_cgpa": float(student["cgpa"]),
        "min_cgpa": float(opening["min_cgpa"]),
        "student_backlogs": int(student["backlogs"]),
        "max_backlogs": int(opening["max_backlogs"]),
        "student_branch": student["branch"],
    }


def compute_match_score(
    conn: sqlite3.Connection,
    student_id: int,
    opening_id: int,
) -> dict[str, Any] | None:
    """Compute explainable 0-1 score for an eligible (student, opening) pair.

    Returns None if the student is ineligible (CGPA, backlogs, or branch).
    """
    eligible, elig_info = check_eligibility(conn, student_id, opening_id)
    if not eligible:
        return None

    req_skills = conn.execute(
        """
        SELECT os.skill_id, sk.skill_name, os.min_score, os.importance
          FROM opening_skill os
          JOIN skill sk ON sk.skill_id = os.skill_id
         WHERE os.opening_id = ?
        """,
        (opening_id,),
    ).fetchall()

    # 1. course_skill: importance-weighted average of normalised course grades per required skill
    if req_skills:
        weighted_sum = 0.0
        total_imp = 0.0
        for rs in req_skills:
            imp = float(rs["importance"])
            row = conn.execute(
                """
                SELECT AVG(sc.grade) AS avg_grade
                  FROM student_course sc
                  JOIN course_skill cs ON cs.course_id = sc.course_id
                 WHERE sc.student_id = ? AND cs.skill_id = ?
                """,
                (student_id, rs["skill_id"]),
            ).fetchone()
            avg_grade = float(row["avg_grade"]) / 100.0 if row and row["avg_grade"] is not None else 0.0
            weighted_sum += imp * avg_grade
            total_imp += imp
        course_skill_score = weighted_sum / total_imp if total_imp > 0 else 0.0
    else:
        course_skill_score = 0.0

    # 2. project: fraction of required skills covered by the student's projects
    if req_skills:
        proj_skill_ids = {
            int(r["skill_id"])
            for r in conn.execute(
                """
                SELECT DISTINCT ps.skill_id
                  FROM project p
                  JOIN project_skill ps ON ps.project_id = p.project_id
                 WHERE p.student_id = ?
                """,
                (student_id,),
            ).fetchall()
        }
        covered = sum(1 for rs in req_skills if int(rs["skill_id"]) in proj_skill_ids)
        project_score = covered / len(req_skills)
    else:
        project_score = 0.0

    # 3. domain: 1.0 for direct interest match, else max relation_weight from related_domain, else 0.0
    student_domains = {
        int(r["domain_id"]): r["domain_name"]
        for r in conn.execute(
            """
            SELECT d.domain_id, d.domain_name
              FROM student_interest si
              JOIN domain d ON d.domain_id = si.domain_id
             WHERE si.student_id = ?
            """,
            (student_id,),
        ).fetchall()
    }
    opening_domains = {
        int(r["domain_id"]): r["domain_name"]
        for r in conn.execute(
            """
            SELECT d.domain_id, d.domain_name
              FROM opening_domain od
              JOIN domain d ON d.domain_id = od.domain_id
             WHERE od.opening_id = ?
            """,
            (opening_id,),
        ).fetchall()
    }

    direct_overlap = set(student_domains) & set(opening_domains)
    is_related_domain = False
    matched_domain_names: list[str] = []
    if direct_overlap:
        domain_score = 1.0
        matched_domain_names = sorted(opening_domains[did] for did in direct_overlap)
    elif student_domains and opening_domains:
        rel_rows = conn.execute(
            """
            SELECT rd.relation_weight, d1.domain_name AS src_name, d2.domain_name AS dst_name
              FROM related_domain rd
              JOIN domain d1 ON d1.domain_id = rd.domain_id
              JOIN domain d2 ON d2.domain_id = rd.related_domain_id
             WHERE (rd.domain_id IN ({s_ph}) AND rd.related_domain_id IN ({o_ph}))
                OR (rd.related_domain_id IN ({s_ph}) AND rd.domain_id IN ({o_ph}))
             ORDER BY rd.relation_weight DESC
            """.format(
                s_ph=",".join("?" for _ in student_domains),
                o_ph=",".join("?" for _ in opening_domains),
            ),
            (*student_domains.keys(), *opening_domains.keys(), *student_domains.keys(), *opening_domains.keys()),
        ).fetchall()
        if rel_rows:
            domain_score = float(rel_rows[0]["relation_weight"])
            is_related_domain = domain_score > 0.0
            matched_domain_names = [f"{rel_rows[0]['src_name']} -> {rel_rows[0]['dst_name']}"]
        else:
            domain_score = 0.0
    else:
        domain_score = 0.0

    # 4. cgpa_norm: cgpa / 10
    cgpa_norm = min(1.0, max(0.0, elig_info["student_cgpa"] / 10.0))

    total = (
        SCORE_WEIGHTS["course_skill"] * course_skill_score
        + SCORE_WEIGHTS["project"] * project_score
        + SCORE_WEIGHTS["domain"] * domain_score
        + SCORE_WEIGHTS["cgpa"] * cgpa_norm
    )

    return {
        "student_id": student_id,
        "opening_id": opening_id,
        "score": round(total, 4),
        "score_pct": int(round(total * 100)),
        "is_related_domain": is_related_domain,
        "matched_domains": matched_domain_names,
        "breakdown": {
            "course_skill": round(course_skill_score, 4),
            "project": round(project_score, 4),
            "domain": round(domain_score, 4),
            "cgpa": round(cgpa_norm, 4),
        },
        "weights": dict(SCORE_WEIGHTS),
    }
