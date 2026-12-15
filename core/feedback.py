"""SQL-driven student skill gap detection and actionable feedback generation."""
import sqlite3
from typing import Any

from core.config import PROJECT_SUGGESTIONS, SCORE_WEIGHTS
from core.scoring import check_eligibility, compute_match_score


def generate_student_feedback(
    conn: sqlite3.Connection,
    student_id: int,
    opening_id: int | None = None,
) -> dict[str, Any] | None:
    """Build actionable feedback for a student targeting an opening (or top recommended opening)."""
    student = conn.execute(
        "SELECT student_id, roll_no, name, branch, cgpa, backlogs FROM student WHERE student_id = ?",
        (student_id,),
    ).fetchone()
    if not student:
        return None

    # Resolve target opening: explicit opening_id, else top eligible recommendation, else #1 preference / first opening.
    target_opening_id = opening_id
    current_score_info: dict[str, Any] | None = None

    if target_opening_id is None:
        opening_rows = conn.execute("SELECT opening_id FROM opening ORDER BY opening_id").fetchall()
        best_score = -1.0
        for row in opening_rows:
            oid = int(row["opening_id"])
            res = compute_match_score(conn, student_id, oid)
            if res is not None and res["score"] > best_score:
                best_score = res["score"]
                target_opening_id = oid
                current_score_info = res
        if target_opening_id is None:
            pref_row = conn.execute(
                "SELECT opening_id FROM preference WHERE student_id = ? ORDER BY rank ASC LIMIT 1",
                (student_id,),
            ).fetchone()
            if pref_row:
                target_opening_id = int(pref_row["opening_id"])
            else:
                any_row = conn.execute("SELECT opening_id FROM opening ORDER BY opening_id LIMIT 1").fetchone()
                target_opening_id = int(any_row["opening_id"]) if any_row else None
    else:
        current_score_info = compute_match_score(conn, student_id, target_opening_id)

    if target_opening_id is None:
        return None

    opening = conn.execute(
        """
        SELECT opening_id, org_name, kind, title, domain, package_display, location,
               capacity, min_cgpa, max_backlogs
          FROM opening
         WHERE opening_id = ?
        """,
        (target_opening_id,),
    ).fetchone()
    if not opening:
        return None

    eligible, elig_gaps = check_eligibility(conn, student_id, target_opening_id)

    # Gap detection in SQL: required opening_skill minus student skills at the required min_score level.
    gap_rows = conn.execute(
        """
        SELECT os.skill_id,
               sk.skill_name,
               os.min_score,
               os.importance,
               COALESCE(
                   (SELECT AVG(sc.grade)
                      FROM student_course sc
                      JOIN course_skill cs ON cs.course_id = sc.course_id
                     WHERE sc.student_id = ? AND cs.skill_id = os.skill_id),
                   0.0
               ) AS current_course_score,
               EXISTS (
                   SELECT 1 FROM student_skill ss
                    WHERE ss.student_id = ? AND ss.skill_id = os.skill_id
               ) AS has_skill,
               EXISTS (
                   SELECT 1
                     FROM project p
                     JOIN project_skill ps ON ps.project_id = p.project_id
                    WHERE p.student_id = ? AND ps.skill_id = os.skill_id
               ) AS has_project
          FROM opening_skill os
          JOIN skill sk ON sk.skill_id = os.skill_id
         WHERE os.opening_id = ?
           AND (
               NOT EXISTS (
                   SELECT 1 FROM student_skill ss
                    WHERE ss.student_id = ? AND ss.skill_id = os.skill_id
               )
               OR COALESCE(
                   (SELECT AVG(sc.grade)
                      FROM student_course sc
                      JOIN course_skill cs ON cs.course_id = sc.course_id
                     WHERE sc.student_id = ? AND cs.skill_id = os.skill_id),
                   0.0
               ) < os.min_score
           )
         ORDER BY os.importance DESC, sk.skill_name
        """,
        (student_id, student_id, student_id, target_opening_id, student_id, student_id),
    ).fetchall()

    missing_skills: list[dict[str, Any]] = []
    gap_skill_ids: list[int] = []
    for r in gap_rows:
        sid_fk = int(r["skill_id"])
        gap_skill_ids.append(sid_fk)
        curr = round(float(r["current_course_score"]), 1)
        req = round(float(r["min_score"]), 1)
        has_sk = bool(r["has_skill"])
        reason = "missing_skill" if not has_sk else f"below_min_score ({curr} < {req})"
        missing_skills.append({
            "skill_id": sid_fk,
            "skill_name": r["skill_name"],
            "min_score": req,
            "current_score": curr,
            "has_skill": has_sk,
            "has_project": bool(r["has_project"]),
            "reason": reason,
        })

    # Weak courses (low grade) and recommended courses to take
    low_grade_courses: list[dict[str, Any]] = []
    courses_to_take: list[dict[str, Any]] = []
    if gap_skill_ids:
        ph = ",".join("?" for _ in gap_skill_ids)
        low_rows = conn.execute(
            f"""
            SELECT DISTINCT c.course_id, c.course_name, sc.grade, sk.skill_name, os.min_score
              FROM student_course sc
              JOIN course c ON c.course_id = sc.course_id
              JOIN course_skill cs ON cs.course_id = c.course_id
              JOIN skill sk ON sk.skill_id = cs.skill_id
              JOIN opening_skill os ON os.skill_id = cs.skill_id AND os.opening_id = ?
             WHERE sc.student_id = ?
               AND cs.skill_id IN ({ph})
               AND sc.grade < os.min_score
             ORDER BY sc.grade ASC
            """,
            (target_opening_id, student_id, *gap_skill_ids),
        ).fetchall()
        low_grade_courses = [
            {
                "course_id": int(r["course_id"]),
                "course_name": r["course_name"],
                "grade": round(float(r["grade"]), 1),
                "target_grade": round(float(r["min_score"]), 1),
                "skill_name": r["skill_name"],
            }
            for r in low_rows
        ]

        take_rows = conn.execute(
            f"""
            SELECT DISTINCT c.course_id, c.course_name, sk.skill_name
              FROM course c
              JOIN course_skill cs ON cs.course_id = c.course_id
              JOIN skill sk ON sk.skill_id = cs.skill_id
             WHERE cs.skill_id IN ({ph})
               AND NOT EXISTS (
                   SELECT 1 FROM student_course sc
                    WHERE sc.student_id = ? AND sc.course_id = c.course_id
               )
             ORDER BY c.course_name
            """,
            (*gap_skill_ids, student_id),
        ).fetchall()
        courses_to_take = [
            {
                "course_id": int(r["course_id"]),
                "course_name": r["course_name"],
                "builds_skill": r["skill_name"],
            }
            for r in take_rows
        ]

    # Project suggestions for each missing/weak skill
    project_suggestions: list[dict[str, str]] = [
        {
            "skill_name": ms["skill_name"],
            "idea": PROJECT_SUGGESTIONS.get(
                ms["skill_name"],
                f"Build a portfolio project demonstrating {ms['skill_name']}",
            ),
        }
        for ms in missing_skills
    ]

    # Related roles / domains via related_domain
    related_rows = conn.execute(
        """
        SELECT DISTINCT
               CASE WHEN rd.domain_id = si.domain_id THEN d2.domain_name ELSE d1.domain_name END AS related_domain,
               rd.relation_weight,
               CASE WHEN rd.domain_id = si.domain_id THEN d1.domain_name ELSE d2.domain_name END AS from_interest
          FROM student_interest si
          JOIN related_domain rd
            ON rd.domain_id = si.domain_id OR rd.related_domain_id = si.domain_id
          JOIN domain d1 ON d1.domain_id = rd.domain_id
          JOIN domain d2 ON d2.domain_id = rd.related_domain_id
         WHERE si.student_id = ?
         ORDER BY rd.relation_weight DESC
        """,
        (student_id,),
    ).fetchall()
    related_roles = [
        {
            "domain": r["related_domain"],
            "from_interest": r["from_interest"],
            "relation_weight": round(float(r["relation_weight"]), 2),
        }
        for r in related_rows
    ]

    # Score uplift estimate if gaps are closed
    all_req = conn.execute(
        """
        SELECT os.skill_id, os.min_score, os.importance,
               COALESCE(
                   (SELECT AVG(sc.grade)
                      FROM student_course sc
                      JOIN course_skill cs ON cs.course_id = sc.course_id
                     WHERE sc.student_id = ? AND cs.skill_id = os.skill_id),
                   0.0
               ) AS curr_grade
          FROM opening_skill os
         WHERE os.opening_id = ?
        """,
        (student_id, target_opening_id),
    ).fetchall()

    if all_req:
        total_imp = sum(float(r["importance"]) for r in all_req)
        proj_course_sum = sum(
            float(r["importance"]) * (max(float(r["curr_grade"]), max(float(r["min_score"]), 80.0)) / 100.0)
            for r in all_req
        )
        projected_course_skill = proj_course_sum / total_imp if total_imp > 0 else 0.0
        projected_project = 1.0
    else:
        projected_course_skill = 0.0
        projected_project = 0.0

    curr_bd = (
        current_score_info["breakdown"]
        if current_score_info
        else {"course_skill": 0.0, "project": 0.0, "domain": 0.0, "cgpa": round(float(student["cgpa"]) / 10.0, 4)}
    )
    current_total = current_score_info["score"] if current_score_info else 0.0
    projected_domain = curr_bd["domain"]
    projected_cgpa = max(curr_bd["cgpa"], round(float(opening["min_cgpa"]) / 10.0, 4))
    projected_total = round(
        SCORE_WEIGHTS["course_skill"] * projected_course_skill
        + SCORE_WEIGHTS["project"] * projected_project
        + SCORE_WEIGHTS["domain"] * projected_domain
        + SCORE_WEIGHTS["cgpa"] * projected_cgpa,
        4,
    )

    return {
        "student": dict(student),
        "target_opening": dict(opening),
        "eligible": eligible,
        "missing_skills": missing_skills,
        "weak_courses": {
            "low_grade_courses": low_grade_courses,
            "courses_to_take": courses_to_take,
        },
        "project_suggestions": project_suggestions,
        "eligibility_gaps": elig_gaps,
        "related_roles": related_roles,
        "score_uplift": {
            "current_score": round(current_total, 4),
            "projected_score": projected_total,
            "estimated_gain": round(max(0.0, projected_total - current_total), 4),
            "breakdown_current": curr_bd,
            "breakdown_projected": {
                "course_skill": round(projected_course_skill, 4),
                "project": round(projected_project, 4),
                "domain": round(projected_domain, 4),
                "cgpa": round(projected_cgpa, 4),
            },
        },
    }
