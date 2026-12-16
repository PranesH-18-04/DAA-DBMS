import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import inspect as sa_inspect
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.algorithms.inverted_index import SkillInvertedIndex
from app.algorithms.ranking_heap import top_k_ranked
from app.db.models import (
    RelatedRole,
    Role,
    RoleRequiredSkill,
    StudentCourseGrade,
    StudentProfile,
    StudentSkill,
)
from app.services.experiences_service import get_top_topics_by_company


def evaluate_eligibility(profile: StudentProfile, role: Role) -> tuple[bool, list[str]]:
    """Evaluate hard eligibility constraints (CGPA, active backlogs, allowed branches)."""
    reasons: list[str] = []
    if profile.cgpa < role.min_cgpa:
        reasons.append(
            f"CGPA {profile.cgpa:.2f} is below required minimum {role.min_cgpa:.2f}."
        )
    if profile.active_backlogs > role.max_backlogs:
        reasons.append(
            f"Active backlogs ({profile.active_backlogs}) exceed allowed maximum ({role.max_backlogs})."
        )
    allowed = {b.strip().upper() for b in (role.allowed_branches or []) if b.strip()}
    if allowed and profile.branch.strip().upper() not in allowed:
        reasons.append(
            f"Branch {profile.branch} is not in allowed branches ({', '.join(sorted(allowed))})."
        )
    return (len(reasons) == 0), reasons


def compute_role_gap(
    *,
    profile: StudentProfile,
    role: Role,
    student_skill_map: dict[int, int],
    courses_by_skill: dict[int, list[StudentCourseGrade]],
    eligibility_by_role: dict[int, tuple[bool, list[str]]],
    related_edges_by_role: dict[int, list[tuple[Role, float, str]]],
    coverage_by_role: dict[int, float],
    topics_by_company: dict[int, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Compute a complete skill-gap report for a single role using preloaded in-memory maps."""
    eligible, eligibility_reasons = eligibility_by_role[role.id]

    skill_comparisons: list[dict[str, Any]] = []
    missing_skills: list[dict[str, Any]] = []
    partial_deficits: list[dict[str, Any]] = []
    met_skills: list[dict[str, Any]] = []
    weak_courses: list[dict[str, Any]] = []
    suggested_projects: list[dict[str, Any]] = []

    req_skills = sorted(role.required_skills, key=lambda r: (-r.weight, r.skill_id))
    total_weight = sum(req.weight for req in req_skills)
    weighted_achieved = 0.0

    seen_project_skills: set[int] = set()
    role_skill_ids: set[int] = set()

    for req in req_skills:
        role_skill_ids.add(req.skill_id)
        current_level = student_skill_map.get(req.skill_id, 0)
        deficit = max(0, req.min_level - current_level)
        ratio = min(1.0, current_level / max(1, req.min_level))
        weighted_achieved += req.weight * ratio

        if current_level == 0:
            status = "missing"
        elif current_level < req.min_level:
            status = "partial"
        else:
            status = "met"

        entry = {
            "skill_id": req.skill_id,
            "skill_name": req.skill.name,
            "category": req.skill.category,
            "required_level": req.min_level,
            "current_level": current_level,
            "deficit": deficit,
            "weight": round(req.weight, 3),
            "status": status,
        }
        skill_comparisons.append(entry)
        if status == "missing":
            missing_skills.append(entry)
        elif status == "partial":
            partial_deficits.append(entry)
        else:
            met_skills.append(entry)

        if status in {"missing", "partial"} and req.skill_id not in seen_project_skills:
            seen_project_skills.add(req.skill_id)
            suggested_projects.append(
                {
                    "skill_id": req.skill_id,
                    "skill_name": req.skill.name,
                    "priority_score": round(req.weight * deficit, 3),
                    "project_idea": req.skill.suggested_project_template,
                }
            )

    for sid in sorted(role_skill_ids):
        for course in courses_by_skill.get(sid, []):
            if course.grade_points < 7.5:
                weak_courses.append(
                    {
                        "course_code": course.course_code,
                        "course_name": course.course_name,
                        "related_skill_id": course.related_skill_id,
                        "related_skill_name": course.related_skill.name if course.related_skill else "",
                        "grade_points": course.grade_points,
                    }
                )
    weak_courses.sort(key=lambda c: c["grade_points"])
    suggested_projects.sort(key=lambda p: (-p["priority_score"], p["skill_name"]))

    skill_coverage = 1.0 if total_weight == 0 else round(min(1.0, weighted_achieved / total_weight), 4)

    related_items = []
    for rel_role, rel_weight, reason in related_edges_by_role.get(role.id, []):
        rel_eligible, _ = eligibility_by_role.get(rel_role.id, (False, []))
        related_items.append(
            {
                "role_id": rel_role.id,
                "company_id": rel_role.company_id,
                "company_name": rel_role.company.name,
                "title": rel_role.title,
                "domain": rel_role.domain,
                "relation_weight": round(rel_weight, 2),
                "reason": reason,
                "eligible": rel_eligible,
                "skill_coverage": coverage_by_role.get(rel_role.id, 0.0),
            }
        )
    related_items.sort(key=lambda x: (-x["relation_weight"], x["role_id"]))

    return {
        "role_id": role.id,
        "company_id": role.company_id,
        "company_name": role.company.name,
        "role_title": role.title,
        "domain": role.domain,
        "ctc_min_lpa": role.ctc_min_lpa,
        "ctc_max_lpa": role.ctc_max_lpa,
        "eligible": eligible,
        "eligibility_reasons": eligibility_reasons,
        "skill_coverage": skill_coverage,
        "all_requirements_met": eligible and len(missing_skills) == 0 and len(partial_deficits) == 0,
        "skill_comparisons": skill_comparisons,
        "missing_skills": missing_skills,
        "partial_deficits": partial_deficits,
        "met_skills": met_skills,
        "weak_courses": weak_courses,
        "suggested_projects": suggested_projects,
        "related_roles": related_items,
        "top_experience_topics": (topics_by_company or {}).get(role.company_id, []),
    }


def build_student_skill_gaps_payload(
    db: Session,
    *,
    user_id: uuid.UUID,
    inspect_role_id: int | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    """
    Compute target skill gaps and top-k skill-recommended roles for the authenticated student.
    Uses 3 eager-loaded queries (zero N+1) + SkillInvertedIndex + top_k_ranked min-heap.
    """
    profile = db.scalar(
        select(StudentProfile)
        .where(StudentProfile.user_id == user_id)
        .options(
            selectinload(StudentProfile.skills).joinedload(StudentSkill.skill),
            selectinload(StudentProfile.course_grades).joinedload(StudentCourseGrade.related_skill),
            selectinload(StudentProfile.projects),
            selectinload(StudentProfile.target_roles),
        )
    )
    if not profile:
        raise ValueError("Student profile not found")

    all_roles = db.scalars(
        select(Role)
        .options(
            joinedload(Role.company),
            selectinload(Role.required_skills).joinedload(RoleRequiredSkill.skill),
        )
        .order_by(Role.id)
    ).unique().all()

    all_related = db.scalars(select(RelatedRole)).all()
    bind = db.get_bind()
    topics_by_company = (
        get_top_topics_by_company(db, top_n=5)
        if bind is not None and sa_inspect(bind).has_table("interview_experiences")
        else {}
    )

    roles_by_id: dict[int, Role] = {r.id: r for r in all_roles}
    student_skill_map: dict[int, int] = {ss.skill_id: ss.level for ss in profile.skills}

    courses_by_skill: dict[int, list[StudentCourseGrade]] = defaultdict(list)
    for cg in profile.course_grades:
        courses_by_skill[cg.related_skill_id].append(cg)

    # Build SkillInvertedIndex once across all role requirements: O(E)
    req_tuples: list[tuple[int, int, str, int, float]] = []
    role_total_weight: dict[int, float] = {}
    for role in all_roles:
        w_sum = 0.0
        for req in role.required_skills:
            req_tuples.append((role.id, req.skill_id, req.skill.name, req.min_level, req.weight))
            w_sum += req.weight
        role_total_weight[role.id] = w_sum

    inv_index = SkillInvertedIndex.from_requirements(req_tuples)
    raw_role_scores = inv_index.score_roles_for_student_skills(student_skill_map)

    coverage_by_role: dict[int, float] = {}
    eligibility_by_role: dict[int, tuple[bool, list[str]]] = {}
    for role in all_roles:
        eligibility_by_role[role.id] = evaluate_eligibility(profile, role)
        w_sum = role_total_weight.get(role.id, 0.0)
        if w_sum == 0.0:
            coverage_by_role[role.id] = 1.0
        else:
            coverage_by_role[role.id] = round(min(1.0, raw_role_scores.get(role.id, 0.0) / w_sum), 4)

    related_edges_by_role: dict[int, list[tuple[Role, float, str]]] = defaultdict(list)
    seen_rel_pairs: set[tuple[int, int]] = set()
    for rel in all_related:
        src = roles_by_id.get(rel.source_role_id)
        dst = roles_by_id.get(rel.target_role_id)
        if src and dst:
            if (src.id, dst.id) not in seen_rel_pairs:
                seen_rel_pairs.add((src.id, dst.id))
                related_edges_by_role[src.id].append((dst, rel.relation_weight, rel.reason))
            if (dst.id, src.id) not in seen_rel_pairs:
                seen_rel_pairs.add((dst.id, src.id))
                related_edges_by_role[dst.id].append((src, rel.relation_weight, rel.reason))

    target_role_ids = [tr.role_id for tr in profile.target_roles if tr.role_id in roles_by_id]
    target_gaps = [
        compute_role_gap(
            profile=profile,
            role=roles_by_id[rid],
            student_skill_map=student_skill_map,
            courses_by_skill=courses_by_skill,
            eligibility_by_role=eligibility_by_role,
            related_edges_by_role=related_edges_by_role,
            coverage_by_role=coverage_by_role,
            topics_by_company=topics_by_company,
        )
        for rid in target_role_ids
    ]

    inspected_gap = None
    if inspect_role_id is not None:
        if inspect_role_id not in roles_by_id:
            raise LookupError(f"Role ID {inspect_role_id} does not exist")
        inspected_gap = compute_role_gap(
            profile=profile,
            role=roles_by_id[inspect_role_id],
            student_skill_map=student_skill_map,
            courses_by_skill=courses_by_skill,
            eligibility_by_role=eligibility_by_role,
            related_edges_by_role=related_edges_by_role,
            coverage_by_role=coverage_by_role,
            topics_by_company=topics_by_company,
        )

    # Top-k recommended roles via O(n log k) min-heap
    candidates = []
    target_set = set(target_role_ids)
    for role in all_roles:
        elig, _ = eligibility_by_role[role.id]
        cov = coverage_by_role[role.id]
        # Rank eligible roles higher, then higher skill coverage
        rank_score = (1.0 if elig else 0.0) + cov
        candidates.append(
            {
                "role_id": role.id,
                "company_id": role.company_id,
                "company_name": role.company.name,
                "role_title": role.title,
                "domain": role.domain,
                "ctc_min_lpa": role.ctc_min_lpa,
                "ctc_max_lpa": role.ctc_max_lpa,
                "eligible": elig,
                "skill_coverage": cov,
                "is_target": role.id in target_set,
                "_rank_score": rank_score,
            }
        )

    top_recs = top_k_ranked(
        candidates,
        top_k,
        key=lambda c: c["_rank_score"],
        tie_breaker=lambda c: c["role_id"],
    )
    for rec in top_recs:
        rec.pop("_rank_score", None)

    return {
        "student_branch": profile.branch,
        "student_cgpa": profile.cgpa,
        "student_active_backlogs": profile.active_backlogs,
        "target_gaps": target_gaps,
        "inspected_gap": inspected_gap,
        "top_recommended_roles": top_recs,
    }
