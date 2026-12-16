import uuid
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.algorithms.mcmf_allocator import CandidateEdge, solve_mcmf_allocation
from app.algorithms.ranking_heap import top_k_ranked
from app.db.models import (
    PlacementRecord,
    Role,
    RoleRequiredSkill,
    Skill,
    StudentProfile,
    StudentSkill,
)
from app.ml.selection_model import (
    GlobalSelectionModel,
    compute_live_fit_breakdown,
    samples_from_placement_records,
)
from app.services.gap_engine import evaluate_eligibility


def _student_inputs(profile: StudentProfile) -> tuple[dict[int, int], dict[int, list[float]], list[str]]:
    skill_map = {ss.skill_id: ss.level for ss in profile.skills}
    courses_by_skill: dict[int, list[float]] = defaultdict(list)
    for cg in profile.course_grades:
        courses_by_skill[cg.related_skill_id].append(cg.grade_points)
    proj_tags = [tag for proj in profile.projects for tag in (proj.tech_tags or [])]
    return skill_map, courses_by_skill, proj_tags


def _load_roles_and_model(db: Session) -> tuple[list[Role], dict[int, Role], GlobalSelectionModel]:
    roles = db.scalars(
        select(Role)
        .options(
            joinedload(Role.company),
            selectinload(Role.required_skills).joinedload(RoleRequiredSkill.skill),
        )
        .order_by(Role.id)
    ).unique().all()
    roles_by_id = {r.id: r for r in roles}
    records = db.scalars(select(PlacementRecord)).all()
    samples = samples_from_placement_records(records, roles_by_id)
    model = GlobalSelectionModel.train_from_samples(samples)
    return roles, roles_by_id, model


def get_student_chances(db: Session, *, user_id: uuid.UUID, top_k: int = 10) -> dict[str, Any]:
    profile = db.scalar(
        select(StudentProfile)
        .where(StudentProfile.user_id == user_id)
        .options(
            selectinload(StudentProfile.skills).joinedload(StudentSkill.skill),
            selectinload(StudentProfile.course_grades),
            selectinload(StudentProfile.projects),
        )
    )
    if not profile:
        raise ValueError("Student profile not found")

    roles, _, model = _load_roles_and_model(db)
    skill_map, courses_by_skill, proj_tags = _student_inputs(profile)

    evaluated: list[dict[str, Any]] = []
    for role in roles:
        eligible, reasons = evaluate_eligibility(profile, role)
        breakdown = compute_live_fit_breakdown(
            cgpa=profile.cgpa,
            interests=list(profile.interests or []),
            student_skill_map=skill_map,
            courses_by_skill=courses_by_skill,
            project_tech_tags=proj_tags,
            role=role,
        )
        prob = model.predict_probability(
            eligible=eligible,
            role_id=role.id,
            breakdown=breakdown,
        )
        role_diff = model.role_difficulty_for(role.id)

        actionable_skills = []
        for req in sorted(role.required_skills, key=lambda r: (-r.weight, r.skill_id)):
            cur = skill_map.get(req.skill_id, 0)
            actionable_skills.append(
                {
                    "skill_id": req.skill_id,
                    "skill_name": req.skill.name,
                    "current_level": cur,
                    "required_level": req.min_level,
                    "needs_boost": cur < req.min_level,
                }
            )

        evaluated.append(
            {
                "role_id": role.id,
                "company_id": role.company_id,
                "company_name": role.company.name,
                "role_title": role.title,
                "domain": role.domain,
                "ctc_min_lpa": role.ctc_min_lpa,
                "ctc_max_lpa": role.ctc_max_lpa,
                "eligible": eligible,
                "eligibility_reasons": reasons,
                "probability": prob,
                "chance_pct": round(prob * 100.0, 1),
                "skill_fit_score": breakdown.skill_fit_score,
                "skill_coverage": breakdown.skill_coverage,
                "role_difficulty": role_diff,
                "factor_breakdown": {
                    **breakdown.to_dict(),
                    "role_difficulty": role_diff,
                },
                "actionable_skills": actionable_skills,
                "_heap_score": (1.0 + prob) if eligible else 0.0,
            }
        )

    ranked = top_k_ranked(
        evaluated,
        top_k,
        key=lambda item: item["_heap_score"],
        tie_breaker=lambda item: item["role_id"],
    )
    for item in ranked:
        item.pop("_heap_score", None)

    metrics = model.metrics_summary()
    return {
        "model_mode": model.model_mode,
        "estimate_notice": "Estimate, not a guarantee",
        "contains_sample_data": model.contains_sample_data,
        "illustrative_notice": metrics["illustrative_notice"],
        "ranked_chances": ranked,
    }


def simulate_what_if(
    db: Session,
    *,
    user_id: uuid.UUID,
    role_id: int,
    skill_id: int,
    target_level: int | None = None,
) -> dict[str, Any]:
    """Pure computation: simulates raising a skill level without writing to the database."""
    profile = db.scalar(
        select(StudentProfile)
        .where(StudentProfile.user_id == user_id)
        .options(
            selectinload(StudentProfile.skills).joinedload(StudentSkill.skill),
            selectinload(StudentProfile.course_grades),
            selectinload(StudentProfile.projects),
        )
    )
    if not profile:
        raise ValueError("Student profile not found")

    roles, roles_by_id, model = _load_roles_and_model(db)
    _ = roles
    role = roles_by_id.get(role_id)
    if not role:
        raise LookupError(f"Role ID {role_id} does not exist")

    skill = db.get(Skill, skill_id)
    if not skill:
        raise LookupError(f"Skill ID {skill_id} does not exist")

    req_match = next((r for r in role.required_skills if r.skill_id == skill_id), None)
    default_target = req_match.min_level if req_match else 5
    desired_level = target_level if target_level is not None else default_target

    skill_map, courses_by_skill, proj_tags = _student_inputs(profile)
    current_level = skill_map.get(skill_id, 0)
    simulated_level = max(current_level, min(5, max(1, desired_level)))

    eligible, reasons = evaluate_eligibility(profile, role)

    baseline_bd = compute_live_fit_breakdown(
        cgpa=profile.cgpa,
        interests=list(profile.interests or []),
        student_skill_map=skill_map,
        courses_by_skill=courses_by_skill,
        project_tech_tags=proj_tags,
        role=role,
    )
    baseline_prob = model.predict_probability(
        eligible=eligible, role_id=role.id, breakdown=baseline_bd
    )

    sim_skill_map = dict(skill_map)
    sim_skill_map[skill_id] = simulated_level
    sim_bd = compute_live_fit_breakdown(
        cgpa=profile.cgpa,
        interests=list(profile.interests or []),
        student_skill_map=sim_skill_map,
        courses_by_skill=courses_by_skill,
        project_tech_tags=proj_tags,
        role=role,
    )
    sim_prob = model.predict_probability(
        eligible=eligible, role_id=role.id, breakdown=sim_bd
    )

    base_pct = round(baseline_prob * 100.0, 1)
    sim_pct = round(sim_prob * 100.0, 1)

    return {
        "role_id": role.id,
        "company_name": role.company.name,
        "role_title": role.title,
        "skill_id": skill.id,
        "skill_name": skill.name,
        "current_level": current_level,
        "simulated_level": simulated_level,
        "eligible": eligible,
        "eligibility_reasons": reasons,
        "baseline_probability": baseline_prob,
        "baseline_chance_pct": base_pct,
        "simulated_probability": sim_prob,
        "simulated_chance_pct": sim_pct,
        "delta_pct": round(sim_pct - base_pct, 1),
        "model_mode": model.model_mode,
        "estimate_notice": "Estimate, not a guarantee",
    }


def get_faculty_model_metrics(db: Session) -> dict[str, Any]:
    _, _, model = _load_roles_and_model(db)
    return model.metrics_summary()


def run_faculty_mcmf_simulation(
    db: Session,
    *,
    seat_overrides: dict[int, int] | None = None,
) -> dict[str, Any]:
    """
    Pure simulation of seat allocation via Min-Cost Max-Flow.
    Never modifies placement_records or roles in the database.
    """
    roles, roles_by_id, model = _load_roles_and_model(db)
    overrides = seat_overrides or {}
    for rid, cap in overrides.items():
        if rid not in roles_by_id:
            raise LookupError(f"Role ID {rid} does not exist")
        if cap < 0:
            raise ValueError("Seat capacity override must be >= 0")

    students = db.scalars(
        select(StudentProfile)
        .options(
            joinedload(StudentProfile.user),
            selectinload(StudentProfile.skills).joinedload(StudentSkill.skill),
            selectinload(StudentProfile.course_grades),
            selectinload(StudentProfile.projects),
        )
        .order_by(StudentProfile.roll_number)
    ).unique().all()

    student_dicts = [
        {
            "student_id": str(sp.id),
            "roll_number": sp.roll_number,
            "full_name": sp.user.full_name if sp.user else sp.roll_number,
            "branch": sp.branch,
            "cgpa": sp.cgpa,
            "active_backlogs": sp.active_backlogs,
        }
        for sp in students
    ]

    role_dicts = [
        {
            "role_id": r.id,
            "company_name": r.company.name,
            "title": r.title,
            "open_seats": int(overrides.get(r.id, r.open_seats)),
            "default_seats": r.open_seats,
        }
        for r in roles
    ]

    edges: list[CandidateEdge] = []
    for s_idx, sp in enumerate(students):
        skill_map, courses_by_skill, proj_tags = _student_inputs(sp)
        for r_idx, role in enumerate(roles):
            if role_dicts[r_idx]["open_seats"] <= 0:
                continue
            eligible, _ = evaluate_eligibility(sp, role)
            if not eligible:
                continue
            bd = compute_live_fit_breakdown(
                cgpa=sp.cgpa,
                interests=list(sp.interests or []),
                student_skill_map=skill_map,
                courses_by_skill=courses_by_skill,
                project_tech_tags=proj_tags,
                role=role,
            )
            prob = model.predict_probability(eligible=True, role_id=role.id, breakdown=bd)
            edges.append(CandidateEdge(student_idx=s_idx, role_idx=r_idx, probability=prob))

    sim_result = solve_mcmf_allocation(
        students=student_dicts,
        roles=role_dicts,
        eligible_edges=edges,
    )
    return {
        **sim_result,
        "roles_config": role_dicts,
        "total_students": len(student_dicts),
        "total_seats": sum(r["open_seats"] for r in role_dicts),
        "model_mode": model.model_mode,
        "simulation_only_notice": "Simulation only — no placement records or database rows were modified.",
    }
