import io
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.deps import require_faculty, require_faculty_csrf
from app.core.security import hash_invite_token
from app.db.models import AuditLog, FacultyInvite, SystemSetting, User
from app.db.session import get_db, with_db_retry
from app.services.chances_service import (
    get_faculty_model_metrics,
    run_faculty_mcmf_simulation,
)
from app.services.experiences_service import list_moderation_queue, moderate_experience
from app.services.faculty_admin_service import (
    create_company,
    create_placement_record,
    create_skill,
    delete_company,
    delete_placement_record,
    delete_role,
    delete_skill,
    export_placement_report_csv,
    get_faculty_dashboard,
    get_report_summaries,
    import_placement_records,
    list_companies,
    list_placement_records_admin,
    list_roles_detailed,
    list_skills,
    update_company,
    update_related_roles,
    update_skill,
    upsert_role,
)
from app.services.public_placements import is_public_identity_enabled

router = APIRouter(prefix="/api/faculty", tags=["faculty"])


class PrivacyToggleRequest(BaseModel):
    show_student_names_public: bool


class FacultyInviteRequest(BaseModel):
    email: EmailStr
    expires_hours: int = Field(default=48, ge=1, le=168)


class McmfSimulateRequest(BaseModel):
    seat_overrides: dict[int, int] = Field(default_factory=dict)


@router.get("/settings/privacy")
def get_privacy_setting(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    return {
        "show_student_names_public": with_db_retry(db, is_public_identity_enabled)
    }


@router.put("/settings/privacy")
def update_privacy_setting(
    payload: PrivacyToggleRequest,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    def _save(s: Session):
        setting = s.get(SystemSetting, "show_student_names_public")
        new_val = {"enabled": payload.show_student_names_public}
        if setting:
            setting.value = new_val
            setting.updated_by = faculty.id
        else:
            s.add(
                SystemSetting(
                    key="show_student_names_public",
                    value=new_val,
                    updated_by=faculty.id,
                )
            )
        s.add(
            AuditLog(
                actor_user_id=faculty.id,
                action="UPDATE_PUBLIC_PRIVACY_SETTING",
                details={"show_student_names_public": payload.show_student_names_public},
            )
        )
        s.commit()

    with_db_retry(db, _save)
    return {"show_student_names_public": payload.show_student_names_public}


@router.get("/audit-logs")
def list_audit_logs(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    rows = with_db_retry(
        db, lambda s: s.scalars(select(AuditLog).order_by(desc(AuditLog.id)).limit(50)).all()
    )
    return {
        "logs": [
            {
                "id": r.id,
                "actor_user_id": str(r.actor_user_id) if r.actor_user_id else None,
                "action": r.action,
                "details": r.details,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.post("/invite", status_code=status.HTTP_201_CREATED)
def create_faculty_invite(
    payload: FacultyInviteRequest,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    normalized_email = payload.email.strip().lower()
    if with_db_retry(
        db, lambda s: s.scalar(select(User.id).where(User.email == normalized_email))
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A user with this email already exists",
        )

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(UTC) + timedelta(hours=payload.expires_hours)

    def _insert(s: Session):
        invite = FacultyInvite(
            token_hash=hash_invite_token(raw_token),
            email=normalized_email,
            invited_by=faculty.id,
            expires_at=expires_at,
        )
        s.add(invite)
        s.flush()
        s.add(
            AuditLog(
                actor_user_id=faculty.id,
                action="FACULTY_INVITE_CREATED",
                details={"invite_id": invite.id, "email": normalized_email},
            )
        )
        s.commit()
        return invite.id

    invite_id = with_db_retry(db, _insert)
    return {
        "invite_id": invite_id,
        "email": normalized_email,
        "invite_token": raw_token,
        "expires_at": expires_at.isoformat(),
    }


@router.get("/model/metrics")
def faculty_model_metrics(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    return with_db_retry(db, get_faculty_model_metrics)


@router.post("/simulator/allocate")
def faculty_mcmf_allocate(
    payload: McmfSimulateRequest,
    _: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    for rid, cap in payload.seat_overrides.items():
        if cap < 0:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Seat cap for role {rid} must be >= 0",
            )
    try:
        return with_db_retry(
            db,
            lambda s: run_faculty_mcmf_simulation(s, seat_overrides=payload.seat_overrides),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


class ModerationDecisionRequest(BaseModel):
    action: Literal["approve", "reject"]
    moderation_note: str | None = Field(default=None, max_length=1000)


@router.get("/moderation")
def get_moderation_queue(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
    status_filter: Literal["pending", "approved", "rejected", "all"] = Query(
        default="pending", alias="status"
    ),
):
    items = with_db_retry(
        db, lambda s: list_moderation_queue(s, status_filter=status_filter)
    )
    return {"items": items}


@router.patch("/moderation/{exp_id}")
def patch_moderation_decision(
    exp_id: int,
    payload: ModerationDecisionRequest,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: moderate_experience(
                s,
                exp_id=exp_id,
                action=payload.action,
                moderation_note=payload.moderation_note,
                faculty_id=faculty.id,
            ),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc


# ---------------------------------------------------------------------------
# Phase 6: Faculty Dashboard, Catalog CRUD, Consented Import & Safe Export
# ---------------------------------------------------------------------------
class SkillInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str = Field(min_length=1, max_length=64)
    suggested_project_template: str = Field(min_length=3, max_length=500)


class CompanyInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    industry: str = Field(min_length=1, max_length=100)
    website: str | None = Field(default=None, max_length=255)


class RoleRequiredSkillInput(BaseModel):
    skill_id: int = Field(ge=1)
    min_level: int = Field(ge=1, le=5)
    weight: float = Field(gt=0.0, le=1.0)


class RoleInput(BaseModel):
    company_id: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=160)
    domain: str = Field(min_length=1, max_length=100)
    min_cgpa: float = Field(ge=0.0, le=10.0)
    max_backlogs: int = Field(ge=0, le=50)
    allowed_branches: list[str] = Field(min_length=1)
    ctc_min_lpa: float = Field(ge=0.0)
    ctc_max_lpa: float = Field(ge=0.0)
    open_seats: int = Field(ge=0, le=5000)
    required_skills: list[RoleRequiredSkillInput] = Field(default_factory=list)


class RelatedRoleEdgeInput(BaseModel):
    target_role_id: int = Field(ge=1)
    relation_weight: float = Field(gt=0.0, le=1.0)
    reason: str = Field(min_length=2, max_length=255)


class RelatedRolesUpdateRequest(BaseModel):
    edges: list[RelatedRoleEdgeInput] = Field(default_factory=list)


class PlacementRecordInput(BaseModel):
    company_id: int = Field(ge=1)
    role_id: int = Field(ge=1)
    academic_year: int = Field(ge=2000, le=2100)
    branch: str = Field(min_length=1, max_length=32)
    package_lpa: float = Field(ge=0.0, le=500.0)
    selected: bool
    cgpa: float = Field(ge=0.0, le=10.0)
    backlogs: int = Field(default=0, ge=0, le=50)
    skill_fit_score: float = Field(default=0.5, ge=0.0, le=1.0)
    skill_coverage: float = Field(default=0.5, ge=0.0, le=1.0)
    consent_given: bool = False
    student_display_name: str | None = Field(default=None, max_length=120)
    student_roll_label: str | None = Field(default=None, max_length=64)


@router.get("/dashboard")
def faculty_dashboard(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    return with_db_retry(db, get_faculty_dashboard)


@router.get("/skills")
def faculty_list_skills(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    return {"skills": with_db_retry(db, list_skills)}


@router.post("/skills", status_code=status.HTTP_201_CREATED)
def faculty_create_skill(
    payload: SkillInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: create_skill(
                s,
                faculty_id=faculty.id,
                name=payload.name,
                category=payload.category,
                suggested_project_template=payload.suggested_project_template,
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.put("/skills/{skill_id}")
def faculty_update_skill(
    skill_id: int,
    payload: SkillInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: update_skill(
                s,
                skill_id=skill_id,
                faculty_id=faculty.id,
                name=payload.name,
                category=payload.category,
                suggested_project_template=payload.suggested_project_template,
            ),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.delete("/skills/{skill_id}")
def faculty_delete_skill(
    skill_id: int,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        with_db_retry(db, lambda s: delete_skill(s, skill_id=skill_id, faculty_id=faculty.id))
        return {"deleted": True, "skill_id": skill_id}
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/companies")
def faculty_list_companies(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    return {"companies": with_db_retry(db, list_companies)}


@router.post("/companies", status_code=status.HTTP_201_CREATED)
def faculty_create_company(
    payload: CompanyInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: create_company(
                s,
                faculty_id=faculty.id,
                name=payload.name,
                industry=payload.industry,
                website=payload.website,
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.put("/companies/{company_id}")
def faculty_update_company(
    company_id: int,
    payload: CompanyInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: update_company(
                s,
                company_id=company_id,
                faculty_id=faculty.id,
                name=payload.name,
                industry=payload.industry,
                website=payload.website,
            ),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.delete("/companies/{company_id}")
def faculty_delete_company(
    company_id: int,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        with_db_retry(
            db, lambda s: delete_company(s, company_id=company_id, faculty_id=faculty.id)
        )
        return {"deleted": True, "company_id": company_id}
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/roles")
def faculty_list_roles(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
):
    return {"roles": with_db_retry(db, list_roles_detailed)}


@router.post("/roles", status_code=status.HTTP_201_CREATED)
def faculty_create_role(
    payload: RoleInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: upsert_role(
                s,
                role_id=None,
                faculty_id=faculty.id,
                company_id=payload.company_id,
                title=payload.title,
                domain=payload.domain,
                min_cgpa=payload.min_cgpa,
                max_backlogs=payload.max_backlogs,
                allowed_branches=payload.allowed_branches,
                ctc_min_lpa=payload.ctc_min_lpa,
                ctc_max_lpa=payload.ctc_max_lpa,
                open_seats=payload.open_seats,
                required_skills=[r.model_dump() for r in payload.required_skills],
            ),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.put("/roles/{role_id}")
def faculty_update_role(
    role_id: int,
    payload: RoleInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: upsert_role(
                s,
                role_id=role_id,
                faculty_id=faculty.id,
                company_id=payload.company_id,
                title=payload.title,
                domain=payload.domain,
                min_cgpa=payload.min_cgpa,
                max_backlogs=payload.max_backlogs,
                allowed_branches=payload.allowed_branches,
                ctc_min_lpa=payload.ctc_min_lpa,
                ctc_max_lpa=payload.ctc_max_lpa,
                open_seats=payload.open_seats,
                required_skills=[r.model_dump() for r in payload.required_skills],
            ),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.put("/roles/{role_id}/related")
def faculty_update_related_roles(
    role_id: int,
    payload: RelatedRolesUpdateRequest,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: update_related_roles(
                s,
                source_role_id=role_id,
                faculty_id=faculty.id,
                edges=[e.model_dump() for e in payload.edges],
            ),
        )
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.delete("/roles/{role_id}")
def faculty_delete_role(
    role_id: int,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        with_db_retry(db, lambda s: delete_role(s, role_id=role_id, faculty_id=faculty.id))
        return {"deleted": True, "role_id": role_id}
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/placements")
def faculty_list_placements(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
):
    return {
        "records": with_db_retry(
            db, lambda s: list_placement_records_admin(s, limit=limit, offset=offset)
        )
    }


@router.post("/placements", status_code=status.HTTP_201_CREATED)
def faculty_create_placement(
    payload: PlacementRecordInput,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        return with_db_retry(
            db,
            lambda s: create_placement_record(
                s,
                faculty_id=faculty.id,
                **payload.model_dump(),
            ),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.delete("/placements/{record_id}")
def faculty_delete_placement(
    record_id: int,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
):
    try:
        with_db_retry(
            db,
            lambda s: delete_placement_record(s, record_id=record_id, faculty_id=faculty.id),
        )
        return {"deleted": True, "record_id": record_id}
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/placements/import")
async def faculty_import_placements(
    request: Request,
    faculty: Annotated[User, Depends(require_faculty_csrf)],
    db: Annotated[Session, Depends(get_db)],
    file: Annotated[UploadFile | None, File()] = None,
    consent_confirmed: Annotated[bool | None, Form()] = None,
):
    """Import consented CSV or JSON placement records (multipart upload or JSON body)."""
    content_type = (request.headers.get("content-type") or "").lower()
    raw_bytes: bytes | None = None
    filename: str | None = None
    json_rows: list[dict[str, Any]] | None = None
    effective_consent = bool(consent_confirmed)

    if "application/json" in content_type:
        try:
            body = await request.json()
        except json.JSONDecodeError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid JSON payload",
            ) from exc
        if not isinstance(body, dict):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="JSON payload must be an object with consent_confirmed and records",
            )
        effective_consent = body.get("consent_confirmed") is True
        raw_records = body.get("records")
        if not isinstance(raw_records, list):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="'records' must be a list",
            )
        json_rows = raw_records
    else:
        if file is not None:
            filename = file.filename
            raw_bytes = await file.read()

    try:
        return with_db_retry(
            db,
            lambda s: import_placement_records(
                s,
                faculty_id=faculty.id,
                consent_confirmed=effective_consent,
                raw_bytes=raw_bytes,
                filename=filename,
                json_rows=json_rows,
            ),
        )
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
    except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)
        ) from exc


@router.get("/reports/summary")
def faculty_reports_summary(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
    group_by: Literal["company", "role"] = Query(default="company"),
):
    return {
        "group_by": group_by,
        "rows": with_db_retry(db, lambda s: get_report_summaries(s, group_by=group_by)),
    }


@router.get("/reports/export")
def faculty_reports_export(
    _: Annotated[User, Depends(require_faculty)],
    db: Annotated[Session, Depends(get_db)],
    group_by: Literal["company", "role"] = Query(default="company"),
):
    csv_text = with_db_retry(
        db, lambda s: export_placement_report_csv(s, group_by=group_by)
    )
    filename = f"placewise_{group_by}_report.csv"
    return StreamingResponse(
        io.StringIO(csv_text),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
