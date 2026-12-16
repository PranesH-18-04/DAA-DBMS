"""
Shared feature computation for Selection Probability training, live serving, and What-If.

Using one canonical function (`compute_fit_and_coverage`) ensures training features,
live student predictions, and What-If simulations never drift apart.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class FitBreakdown:
    skill_coverage: float
    skill_fit_score: float
    course_score: float
    project_score: float
    interest_score: float
    cgpa_norm: float

    def to_dict(self) -> dict[str, float]:
        return {
            "skill_coverage": self.skill_coverage,
            "skill_fit_score": self.skill_fit_score,
            "course_score": self.course_score,
            "project_score": self.project_score,
            "interest_score": self.interest_score,
            "cgpa_norm": self.cgpa_norm,
        }


def compute_fit_and_coverage(
    *,
    cgpa: float,
    interests: Sequence[str],
    student_skill_map: Mapping[int, int],
    courses_by_skill: Mapping[int, Sequence[float]],
    project_tech_tags: Sequence[str],
    role_domain: str,
    role_requirements: Sequence[tuple[int, str, int, float]],
) -> FitBreakdown:
    """
    Canonical deterministic computation of `skill_coverage` and `skill_fit_score` in [0, 1].

    Parameters:
    - `student_skill_map`: {skill_id: level (1..5)}
    - `courses_by_skill`: {related_skill_id: [grade_points (0..10), ...]}
    - `project_tech_tags`: list of canonical skill names from student's projects
    - `role_requirements`: sequence of (skill_id, skill_name, min_level, weight)
    """
    cgpa_norm = round(max(0.0, min(1.0, float(cgpa) / 10.0)), 4)

    if not role_requirements:
        skill_coverage = 1.0
        course_score = round(cgpa_norm, 4)
        project_score = 1.0 if project_tech_tags else 0.3
    else:
        total_weight = sum(float(w) for _, _, _, w in role_requirements)
        weighted_cov = 0.0
        weighted_proj = 0.0
        course_grades: list[float] = []
        tags_lower = {t.strip().lower() for t in project_tech_tags if t and t.strip()}

        for skill_id, skill_name, min_level, weight in role_requirements:
            cur_level = int(student_skill_map.get(skill_id, 0))
            ratio = min(1.0, max(0.0, cur_level / max(1, int(min_level))))
            weighted_cov += float(weight) * ratio

            if skill_name.strip().lower() in tags_lower:
                weighted_proj += float(weight)

            for gp in courses_by_skill.get(skill_id, ()):
                course_grades.append(max(0.0, min(1.0, float(gp) / 10.0)))

        if total_weight <= 0:
            skill_coverage = 1.0
            project_score = 0.0
        else:
            skill_coverage = round(min(1.0, weighted_cov / total_weight), 4)
            project_score = round(min(1.0, weighted_proj / total_weight), 4)

        course_score = (
            round(sum(course_grades) / len(course_grades), 4)
            if course_grades
            else round(0.5 * cgpa_norm + 0.25, 4)
        )

    domain_l = (role_domain or "").strip().lower()
    interest_match = any(
        (i.strip().lower() in domain_l or domain_l in i.strip().lower())
        for i in interests
        if i and i.strip()
    )
    interest_score = 1.0 if (domain_l and interest_match) else 0.3

    raw_fit = (
        0.45 * skill_coverage
        + 0.20 * course_score
        + 0.15 * project_score
        + 0.10 * interest_score
        + 0.10 * cgpa_norm
    )
    skill_fit_score = round(max(0.0, min(1.0, raw_fit)), 4)

    return FitBreakdown(
        skill_coverage=skill_coverage,
        skill_fit_score=skill_fit_score,
        course_score=course_score,
        project_score=project_score,
        interest_score=interest_score,
        cgpa_norm=cgpa_norm,
    )


def extract_features_from_snapshot(
    snapshot: Mapping[str, Any],
    *,
    role_domain: str = "",
    role_requirements: Sequence[tuple[int, str, int, float]] = (),
) -> tuple[float, float, float]:
    """
    Extract `(skill_fit_score, skill_coverage, cgpa_norm)` for a historical placement record.

    If the snapshot carries raw profile fields (`student_skill_map` / `skills`,
    `courses_by_skill`, `project_tech_tags`, `interests`), delegates directly to
    `compute_fit_and_coverage` so training and live inference share one code path.
    Otherwise uses the stored snapshot's `skill_fit_score` and `skill_coverage`.
    """
    cgpa = float(snapshot.get("cgpa", 0.0))
    cgpa_norm = round(max(0.0, min(1.0, cgpa / 10.0)), 4)

    if "student_skill_map" in snapshot:
        raw_skills = {int(k): int(v) for k, v in dict(snapshot["student_skill_map"]).items()}
        raw_courses = {
            int(k): [float(x) for x in v]
            for k, v in dict(snapshot.get("courses_by_skill", {})).items()
        }
        breakdown = compute_fit_and_coverage(
            cgpa=cgpa,
            interests=list(snapshot.get("interests", [])),
            student_skill_map=raw_skills,
            courses_by_skill=raw_courses,
            project_tech_tags=list(snapshot.get("project_tech_tags", [])),
            role_domain=role_domain,
            role_requirements=role_requirements,
        )
        return breakdown.skill_fit_score, breakdown.skill_coverage, breakdown.cgpa_norm

    fit = round(max(0.0, min(1.0, float(snapshot.get("skill_fit_score", 0.5)))), 4)
    cov = round(max(0.0, min(1.0, float(snapshot.get("skill_coverage", fit)))), 4)
    return fit, cov, cgpa_norm
