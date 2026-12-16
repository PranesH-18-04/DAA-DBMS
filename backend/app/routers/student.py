from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.deps import require_student, require_student_csrf
from app.db.models import (
    Company,
    Role,
    Skill,
    StudentCourseGrade,
    StudentProfile,
    StudentProject,
    StudentSkill,
    StudentTargetRole,
    User,
)
from app.db.session import get_db, with_db_retry
from app.services.chances_service import get_student_chances, simulate_what_if
from app.services.experiences_service import (
    list_my_experiences,
    search_approved_experiences,
    submit_experience,
)
from app.services.gap_engine import build_student_skill_gaps_payload
from app.services.profile_validation import validate_project_tech_tags

router = APIRouter(prefix="/api/student", tags=["student"])


class SkillEntryIn(BaseModel):
    skill_id: int = Field(ge=1)
    level: int = Field(ge=1, le=5)


class CourseGradeIn(BaseModel):
    course_code: str = Field(min_length=2, max_length=32)
    course_name: str = Field(min_length=2, max_length=160)
    related_skill_id: int = Field(ge=1)
    grade_points: float = Field(ge=0.0, le=10.0)


class ProjectIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    summary: str = Field(min_length=5, max_length=2000)
    tech_tags: list[str] = Field(default_factory=list)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=200)
    branch: str = Field(min_length=2, max_length=32)
    graduation_year: int = Field(ge=2020, le=2035)
    cgpa: float = Field(ge=0.0, le=10.0)
    active_backlogs: int = Field(ge=0, le=30)
    interests: list[str] = Field(default_factory=list)
    skills: list[SkillEntryIn] = Field(default_factory=list)
    course_grades: list[CourseGradeIn] = Field(default_factory=list)
    projects: list[ProjectIn] = Field(default_factory=list)


def _load_profile(db: Session, user_id) -> StudentProfile:
    profile = db.scalar(
        select(StudentProfile)
        .where(StudentProfile.user_id == user_id)
        .options(
            selectinload(StudentProfile.skills).joinedload(StudentSkill.skill),
            selectinload(StudentProfile.course_grades).joinedload(StudentCourseGrade.related_skill),
            selectinload(StudentProfile.projects),
            selectinload(StudentProfile.target_roles)
            .joinedload(StudentTargetRole.role)
            .joinedload(Role.company),
        )
    )
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student profile not found")
    return profile


def _serialize_profile(user: User, profile: StudentProfile) -> dict:
    return {
        "user": {
            "id": str(user.id),
            "email": user.email,
            "full_name": user.full_name,
            "role": user.role,
        },
        "profile": {
            "id": str(profile.id),
            "roll_number": profile.roll_number,
            "branch": profile.branch,
            "graduation_year": profile.graduation_year,
            "cgpa": profile.cgpa,
            "active_backlogs": profile.active_backlogs,
            "interests": list(profile.interests or []),
            "is_sample": profile.is_sample,
            "skills": [
                {
                    "skill_id": ss.skill_id,
                    "skill_name": ss.skill.name,
                    "category": ss.skill.category,
                    "level": ss.level,
                }
                for ss in sorted(profile.skills, key=lambda x: x.skill.name)
            ],
            "course_grades": [
                {
                    "id": cg.id,
                    "course_code": cg.course_code,
                    "course_name": cg.course_name,
                    "related_skill_id": cg.related_skill_id,
                    "related_skill_name": cg.related_skill.name if cg.related_skill else "",
                    "grade_points": cg.grade_points,
                }
                for cg in profile.course_grades
            ],
            "projects": [
                {
                    "id": p.id,
                    "title": p.title,
                    "summary": p.summary,
                    "tech_tags": list(p.tech_tags or []),
                }
                for p in profile.projects
            ],
            "target_role_ids": [tr.role_id for tr in profile.target_roles],
        },
    }


@router.get("/me")
def get_student_overview(
    student_user: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
):
    profile = with_db_retry(db, lambda s: _load_profile(s, student_user.id))
    return _serialize_profile(student_user, profile)


@router.get("/skills-catalog")
def get_skills_and_roles_catalog(
    _: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
):
    def _load(s: Session):
        skills = s.scalars(select(Skill).order_by(Skill.category, Skill.name)).all()
        companies = s.scalars(select(Company).order_by(Company.name)).all()
        roles = s.scalars(
            select(Role).options(joinedload(Role.company)).order_by(Role.company_id, Role.title)
        ).all()
        return {
            "skills": [
                {
                    "id": sk.id,
                    "name": sk.name,
                    "category": sk.category,
                    "suggested_project_template": sk.suggested_project_template,
                }
                for sk in skills
            ],
            "companies": [
                {
                    "id": c.id,
                    "name": c.name,
                    "industry": c.industry,
                }
                for c in companies
            ],
            "roles": [
                {
                    "id": r.id,
                    "company_id": r.company_id,
                    "company_name": r.company.name,
                    "title": r.title,
                    "domain": r.domain,
                    "min_cgpa": r.min_cgpa,
                    "max_backlogs": r.max_backlogs,
                    "allowed_branches": list(r.allowed_branches or []),
                    "ctc_min_lpa": r.ctc_min_lpa,
                    "ctc_max_lpa": r.ctc_max_lpa,
                }
                for r in roles
            ],
        }

    return with_db_retry(db, _load)


@router.get("/profile")
def get_student_profile(
    student_user: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
):
    profile = with_db_retry(db, lambda s: _load_profile(s, student_user.id))
    return _serialize_profile(student_user, profile)


@router.put("/profile")
def update_student_profile(
    payload: ProfileUpdateRequest,
    student_user: Annotated[User, Depends(require_student_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    profile = _load_profile(db, student_user.id)

    # Validate all referenced skill IDs exist
    all_skills = db.scalars(select(Skill)).all()
    valid_skill_ids = {sk.id for sk in all_skills}

    seen_skill_ids: set[int] = set()
    for sk_in in payload.skills:
        if sk_in.skill_id in seen_skill_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate skill_id {sk_in.skill_id} in skills list",
            )
        seen_skill_ids.add(sk_in.skill_id)
        if sk_in.skill_id not in valid_skill_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown skill_id: {sk_in.skill_id}",
            )

    for cg_in in payload.course_grades:
        if cg_in.related_skill_id not in valid_skill_ids:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Unknown related_skill_id: {cg_in.related_skill_id}",
            )

    validated_projects: list[tuple[str, str, list[str]]] = []
    for proj in payload.projects:
        try:
            canonical_tags = validate_project_tech_tags(db, proj.tech_tags)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=str(exc),
            ) from exc
        validated_projects.append((proj.title.strip(), proj.summary.strip(), canonical_tags))

    if payload.full_name is not None:
        user_row = db.get(User, student_user.id)
        if user_row:
            user_row.full_name = payload.full_name.strip()

    profile.branch = payload.branch.strip().upper()
    profile.graduation_year = payload.graduation_year
    profile.cgpa = payload.cgpa
    profile.active_backlogs = payload.active_backlogs
    profile.interests = [i.strip() for i in payload.interests if i.strip()]

    # Replace child collections cleanly
    db.execute(delete(StudentSkill).where(StudentSkill.student_id == profile.id))
    db.execute(delete(StudentCourseGrade).where(StudentCourseGrade.student_id == profile.id))
    db.execute(delete(StudentProject).where(StudentProject.student_id == profile.id))
    db.flush()

    for sk_in in payload.skills:
        db.add(
            StudentSkill(
                student_id=profile.id,
                skill_id=sk_in.skill_id,
                level=sk_in.level,
            )
        )
    for cg_in in payload.course_grades:
        db.add(
            StudentCourseGrade(
                student_id=profile.id,
                course_code=cg_in.course_code.strip().upper(),
                course_name=cg_in.course_name.strip(),
                related_skill_id=cg_in.related_skill_id,
                grade_points=cg_in.grade_points,
            )
        )
    for title, summary, tags in validated_projects:
        db.add(
            StudentProject(
                student_id=profile.id,
                title=title,
                summary=summary,
                tech_tags=tags,
            )
        )

    db.commit()
    db.expire_all()
    fresh_user = db.get(User, student_user.id)
    assert fresh_user is not None
    updated_profile = _load_profile(db, student_user.id)
    return _serialize_profile(fresh_user, updated_profile)


@router.get("/targets")
def list_target_roles(
    student_user: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
):
    def _load(s: Session):
        profile = _load_profile(s, student_user.id)
        return {
            "targets": [
                {
                    "role_id": tr.role_id,
                    "company_id": tr.role.company_id,
                    "company_name": tr.role.company.name,
                    "role_title": tr.role.title,
                    "domain": tr.role.domain,
                    "ctc_min_lpa": tr.role.ctc_min_lpa,
                    "ctc_max_lpa": tr.role.ctc_max_lpa,
                }
                for tr in profile.target_roles
            ]
        }

    return with_db_retry(db, _load)


@router.post("/targets/{role_id}", status_code=status.HTTP_201_CREATED)
def add_target_role(
    role_id: int,
    student_user: Annotated[User, Depends(require_student_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    role = db.get(Role, role_id)
    if not role:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Role ID {role_id} does not exist",
        )
    profile = _load_profile(db, student_user.id)
    existing = db.scalar(
        select(StudentTargetRole).where(
            StudentTargetRole.student_id == profile.id,
            StudentTargetRole.role_id == role_id,
        )
    )
    if not existing:
        db.add(StudentTargetRole(student_id=profile.id, role_id=role_id))
        db.commit()
    return {"status": "added", "role_id": role_id}


@router.delete("/targets/{role_id}")
def remove_target_role(
    role_id: int,
    student_user: Annotated[User, Depends(require_student_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    role = db.get(Role, role_id)
    if not role:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Role ID {role_id} does not exist",
        )
    profile = _load_profile(db, student_user.id)
    db.execute(
        delete(StudentTargetRole).where(
            StudentTargetRole.student_id == profile.id,
            StudentTargetRole.role_id == role_id,
        )
    )
    db.commit()
    return {"status": "removed", "role_id": role_id}


@router.get("/skill-gaps")
def get_student_skill_gaps(
    student_user: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
    role_id: int | None = Query(default=None, ge=1),
    top_k: int = Query(default=5, ge=1, le=20),
):
    try:
        return with_db_retry(
            db,
            lambda s: build_student_skill_gaps_payload(
                s,
                user_id=student_user.id,
                inspect_role_id=role_id,
                top_k=top_k,
            ),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


class WhatIfRequest(BaseModel):
    role_id: int = Field(ge=1)
    skill_id: int = Field(ge=1)
    target_level: int | None = Field(default=None, ge=1, le=5)


@router.get("/chances")
def student_chances(
    student_user: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
    top_k: int = Query(default=12, ge=1, le=50),
):
    try:
        return with_db_retry(
            db,
            lambda s: get_student_chances(s, user_id=student_user.id, top_k=top_k),
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/chances/what-if")
def student_chances_what_if(
    payload: WhatIfRequest,
    student_user: Annotated[User, Depends(require_student_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: simulate_what_if(
                s,
                user_id=student_user.id,
                role_id=payload.role_id,
                skill_id=payload.skill_id,
                target_level=payload.target_level,
            ),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc



class RoundInput(BaseModel):
    round_number: int = Field(ge=1, le=10)
    round_type: str = Field(min_length=1, max_length=40)
    summary: str = Field(min_length=3, max_length=2000)


class ExperienceSubmitRequest(BaseModel):
    company_id: int = Field(ge=1)
    role_id: int = Field(ge=1)
    technologies: list[str] = Field(default_factory=list)
    rounds: list[RoundInput] = Field(min_length=1, max_length=10)
    topics: list[str] = Field(default_factory=list)
    technical_questions: list[str] = Field(default_factory=list)
    hr_questions: list[str] = Field(default_factory=list)
    difficulty: Literal["easy", "medium", "hard"]
    preparation_notes: str = Field(min_length=10, max_length=4000)


@router.get("/experiences")
def get_approved_experiences(
    _: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None, max_length=200),
    company_id: int | None = Query(default=None, ge=1),
    role_id: int | None = Query(default=None, ge=1),
    technology: str | None = Query(default=None, max_length=60),
    round_type: str | None = Query(default=None, max_length=40),
    topic: str | None = Query(default=None, max_length=80),
    limit: int = Query(default=20, ge=1, le=50),
):
    return with_db_retry(
        db,
        lambda s: search_approved_experiences(
            s,
            q=q,
            company_id=company_id,
            role_id=role_id,
            technology=technology,
            round_type=round_type,
            topic=topic,
            limit=limit,
        ),
    )


@router.post("/experiences", status_code=status.HTTP_201_CREATED)
def post_experience(
    payload: ExperienceSubmitRequest,
    student_user: Annotated[User, Depends(require_student_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: submit_experience(
                s,
                author_user_id=student_user.id,
                company_id=payload.company_id,
                role_id=payload.role_id,
                technologies=payload.technologies,
                rounds=[r.model_dump() for r in payload.rounds],
                topics=payload.topics,
                technical_questions=payload.technical_questions,
                hr_questions=payload.hr_questions,
                difficulty=payload.difficulty,
                preparation_notes=payload.preparation_notes,
            ),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


@router.get("/experiences/mine")
def get_my_submitted_experiences(
    student_user: Annotated[User, Depends(require_student)],
    db: Annotated[Session, Depends(get_db)],
):
    items = with_db_retry(
        db,
        lambda s: list_my_experiences(s, author_user_id=student_user.id),
    )
    return {"submissions": items}
