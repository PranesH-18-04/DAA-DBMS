"""Recommendation and student feedback API endpoints."""
from fastapi import APIRouter, HTTPException, Query

from core.feedback import generate_student_feedback
from core.scoring import compute_match_score
from db.database import get_connection

router = APIRouter(prefix="/api", tags=["recommendations"])


@router.get("/recommend/student/{student_id}")
def recommend_for_student(
    student_id: int,
    kind: str | None = Query(default=None),
    limit: int = Query(default=25, ge=1, le=200),
):
    """Return ranked eligible openings for a student with explainable score breakdowns."""
    conn = get_connection()
    try:
        student = conn.execute(
            "SELECT student_id, roll_no, name, branch, cgpa, backlogs FROM student WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if not student:
            raise HTTPException(status_code=404, detail="Student not found")

        sql = (
            "SELECT opening_id, org_name, kind, title, domain, logo_url, brand_color, "
            "package_display, location, capacity, min_cgpa, max_backlogs "
            "FROM opening"
        )
        params: list[object] = []
        if kind:
            sql += " WHERE kind = ?"
            params.append(kind.upper())
        openings = conn.execute(sql, params).fetchall()

        recs = []
        for o in openings:
            oid = int(o["opening_id"])
            scored = compute_match_score(conn, student_id, oid)
            if scored is None:
                continue
            recs.append({
                **dict(o),
                "score": scored["score"],
                "score_pct": scored["score_pct"],
                "is_related_domain": scored["is_related_domain"],
                "flag": "related domain" if scored["is_related_domain"] else None,
                "matched_domains": scored["matched_domains"],
                "breakdown": scored["breakdown"],
                "weights": scored["weights"],
            })

        recs.sort(key=lambda r: (-r["score"], r["opening_id"]))
        return {
            "student": dict(student),
            "total": len(recs),
            "recommendations": recs[:limit],
        }
    finally:
        conn.close()


@router.get("/recommend/opening/{opening_id}")
def recommend_for_opening(
    opening_id: int,
    limit: int = Query(default=50, ge=1, le=300),
):
    """Return ranked eligible students (company shortlist) for an opening with score breakdowns."""
    conn = get_connection()
    try:
        opening = conn.execute(
            "SELECT opening_id, org_name, kind, title, domain, logo_url, brand_color, "
            "package_display, location, capacity, min_cgpa, max_backlogs "
            "FROM opening WHERE opening_id = ?",
            (opening_id,),
        ).fetchone()
        if not opening:
            raise HTTPException(status_code=404, detail="Opening not found")

        students = conn.execute(
            "SELECT student_id, roll_no, name, branch, cgpa, backlogs FROM student"
        ).fetchall()

        shortlist = []
        for s in students:
            sid = int(s["student_id"])
            scored = compute_match_score(conn, sid, opening_id)
            if scored is None:
                continue
            shortlist.append({
                **dict(s),
                "score": scored["score"],
                "score_pct": scored["score_pct"],
                "is_related_domain": scored["is_related_domain"],
                "flag": "related domain" if scored["is_related_domain"] else None,
                "matched_domains": scored["matched_domains"],
                "breakdown": scored["breakdown"],
                "weights": scored["weights"],
            })

        shortlist.sort(key=lambda r: (-r["score"], -r["cgpa"], r["student_id"]))
        return {
            "opening": dict(opening),
            "total": len(shortlist),
            "shortlist": shortlist[:limit],
        }
    finally:
        conn.close()


@router.get("/feedback/student/{student_id}")
def student_feedback(
    student_id: int,
    opening_id: int | None = Query(default=None),
):
    """Return actionable skill, course, project, eligibility, and uplift feedback for a student."""
    conn = get_connection()
    try:
        fb = generate_student_feedback(conn, student_id, opening_id=opening_id)
        if fb is None:
            raise HTTPException(status_code=404, detail="Student or target opening not found")
        return fb
    finally:
        conn.close()
