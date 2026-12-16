"""
Faculty Dashboard, Catalog & Placement CRUD, Consented CSV/JSON Import, and Safe CSV Export.
"""
from __future__ import annotations

import csv
import io
import json
import statistics
import uuid
from typing import Any

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.db.models import (
    AuditLog,
    Company,
    InterviewExperience,
    PlacementRecord,
    RelatedRole,
    Role,
    RoleRequiredSkill,
    Skill,
    StudentProfile,
    User,
)

MAX_IMPORT_BYTES = 2 * 1024 * 1024  # 2 MB
MAX_IMPORT_ROWS = 1000
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_csv_cell(value: Any) -> str:
    """Defend against spreadsheet formula injection by prefixing risky leading characters with '."""
    text = "" if value is None else str(value)
    if text and text[0] in FORMULA_PREFIXES:
        return "'" + text
    return text


def _log_faculty_action(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    action: str,
    details: dict[str, Any],
) -> None:
    db.add(
        AuditLog(
            actor_user_id=faculty_id,
            action=action,
            details=details,
        )
    )


def get_faculty_dashboard(db: Session) -> dict[str, Any]:
    """Aggregate experience counts (pending/approved/rejected) by company and department."""
    status_counts = {"pending": 0, "approved": 0, "rejected": 0}
    comp_map: dict[str, dict[str, Any]] = {}
    dept_map: dict[str, dict[str, Any]] = {}

    rows = db.execute(
        select(
            InterviewExperience.status,
            Company.name,
            StudentProfile.branch,
        )
        .join(Company, Company.id == InterviewExperience.company_id)
        .outerjoin(User, User.id == InterviewExperience.author_student_id)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
    ).all()

    for status, company_name, branch in rows:
        st = status if status in status_counts else "pending"
        status_counts[st] += 1

        if company_name not in comp_map:
            comp_map[company_name] = {
                "company_name": company_name,
                "pending": 0,
                "approved": 0,
                "rejected": 0,
                "total": 0,
            }
        comp_map[company_name][st] += 1
        comp_map[company_name]["total"] += 1

        dept = branch or "Unspecified"
        if dept not in dept_map:
            dept_map[dept] = {
                "department": dept,
                "pending": 0,
                "approved": 0,
                "rejected": 0,
                "total": 0,
            }
        dept_map[dept][st] += 1
        dept_map[dept]["total"] += 1

    return {
        "totals": {
            **status_counts,
            "total": sum(status_counts.values()),
        },
        "by_company": sorted(comp_map.values(), key=lambda x: (-x["total"], x["company_name"])),
        "by_department": sorted(dept_map.values(), key=lambda x: (-x["total"], x["department"])),
    }


# ---------------------------------------------------------------------------
# Skills CRUD
# ---------------------------------------------------------------------------
def list_skills(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(Skill).order_by(Skill.category, Skill.name)).all()
    return [
        {
            "id": s.id,
            "name": s.name,
            "category": s.category,
            "suggested_project_template": s.suggested_project_template,
        }
        for s in rows
    ]


def create_skill(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    name: str,
    category: str,
    suggested_project_template: str,
) -> dict[str, Any]:
    clean_name = name.strip()
    if db.scalar(select(Skill.id).where(func.lower(Skill.name) == clean_name.lower())):
        raise ValueError(f"Skill '{clean_name}' already exists")
    sk = Skill(
        name=clean_name,
        category=category.strip(),
        suggested_project_template=suggested_project_template.strip(),
    )
    db.add(sk)
    db.flush()
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="SKILL_CREATED",
        details={"skill_id": sk.id, "name": sk.name},
    )
    db.commit()
    return {
        "id": sk.id,
        "name": sk.name,
        "category": sk.category,
        "suggested_project_template": sk.suggested_project_template,
    }


def update_skill(
    db: Session,
    *,
    skill_id: int,
    faculty_id: uuid.UUID,
    name: str,
    category: str,
    suggested_project_template: str,
) -> dict[str, Any]:
    sk = db.get(Skill, skill_id)
    if not sk:
        raise LookupError(f"Skill ID {skill_id} not found")
    sk.name = name.strip()
    sk.category = category.strip()
    sk.suggested_project_template = suggested_project_template.strip()
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="SKILL_UPDATED",
        details={"skill_id": sk.id, "name": sk.name},
    )
    db.commit()
    return {
        "id": sk.id,
        "name": sk.name,
        "category": sk.category,
        "suggested_project_template": sk.suggested_project_template,
    }


def delete_skill(db: Session, *, skill_id: int, faculty_id: uuid.UUID) -> None:
    sk = db.get(Skill, skill_id)
    if not sk:
        raise LookupError(f"Skill ID {skill_id} not found")
    name = sk.name
    db.delete(sk)
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="SKILL_DELETED",
        details={"skill_id": skill_id, "name": name},
    )
    db.commit()


# ---------------------------------------------------------------------------
# Companies CRUD
# ---------------------------------------------------------------------------
def list_companies(db: Session) -> list[dict[str, Any]]:
    rows = db.scalars(select(Company).order_by(Company.name)).all()
    return [
        {
            "id": c.id,
            "name": c.name,
            "industry": c.industry,
            "website": c.website,
            "is_sample": c.is_sample,
        }
        for c in rows
    ]


def create_company(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    name: str,
    industry: str,
    website: str | None,
) -> dict[str, Any]:
    clean_name = name.strip()
    if db.scalar(select(Company.id).where(func.lower(Company.name) == clean_name.lower())):
        raise ValueError(f"Company '{clean_name}' already exists")
    comp = Company(
        name=clean_name,
        industry=industry.strip(),
        website=(website or "").strip() or None,
        is_sample=False,
    )
    db.add(comp)
    db.flush()
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="COMPANY_CREATED",
        details={"company_id": comp.id, "name": comp.name},
    )
    db.commit()
    return {
        "id": comp.id,
        "name": comp.name,
        "industry": comp.industry,
        "website": comp.website,
        "is_sample": comp.is_sample,
    }


def update_company(
    db: Session,
    *,
    company_id: int,
    faculty_id: uuid.UUID,
    name: str,
    industry: str,
    website: str | None,
) -> dict[str, Any]:
    comp = db.get(Company, company_id)
    if not comp:
        raise LookupError(f"Company ID {company_id} not found")
    comp.name = name.strip()
    comp.industry = industry.strip()
    comp.website = (website or "").strip() or None
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="COMPANY_UPDATED",
        details={"company_id": comp.id, "name": comp.name},
    )
    db.commit()
    return {
        "id": comp.id,
        "name": comp.name,
        "industry": comp.industry,
        "website": comp.website,
        "is_sample": comp.is_sample,
    }


def delete_company(db: Session, *, company_id: int, faculty_id: uuid.UUID) -> None:
    comp = db.get(Company, company_id)
    if not comp:
        raise LookupError(f"Company ID {company_id} not found")
    name = comp.name
    db.delete(comp)
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="COMPANY_DELETED",
        details={"company_id": company_id, "name": name},
    )
    db.commit()


# ---------------------------------------------------------------------------
# Roles, Required Skills & Related Roles CRUD
# ---------------------------------------------------------------------------
def _serialize_role(role: Role, related_rows: list[RelatedRole], roles_by_id: dict[int, Role]) -> dict[str, Any]:
    return {
        "id": role.id,
        "company_id": role.company_id,
        "company_name": role.company.name if role.company else "",
        "title": role.title,
        "domain": role.domain,
        "min_cgpa": role.min_cgpa,
        "max_backlogs": role.max_backlogs,
        "allowed_branches": list(role.allowed_branches or []),
        "ctc_min_lpa": role.ctc_min_lpa,
        "ctc_max_lpa": role.ctc_max_lpa,
        "open_seats": role.open_seats,
        "is_sample": role.is_sample,
        "required_skills": [
            {
                "skill_id": req.skill_id,
                "skill_name": req.skill.name if req.skill else "",
                "min_level": req.min_level,
                "weight": req.weight,
            }
            for req in sorted(role.required_skills, key=lambda r: r.skill_id)
        ],
        "related_roles": [
            {
                "target_role_id": rel.target_role_id,
                "target_title": roles_by_id[rel.target_role_id].title if rel.target_role_id in roles_by_id else "",
                "target_company": (
                    roles_by_id[rel.target_role_id].company.name
                    if rel.target_role_id in roles_by_id and roles_by_id[rel.target_role_id].company
                    else ""
                ),
                "relation_weight": rel.relation_weight,
                "reason": rel.reason,
            }
            for rel in related_rows
            if rel.source_role_id == role.id
        ],
    }


def list_roles_detailed(db: Session) -> list[dict[str, Any]]:
    roles = db.scalars(
        select(Role)
        .options(
            joinedload(Role.company),
            selectinload(Role.required_skills).joinedload(RoleRequiredSkill.skill),
        )
        .order_by(Role.company_id, Role.title)
    ).unique().all()
    roles_by_id = {r.id: r for r in roles}
    related = db.scalars(select(RelatedRole)).all()
    return [_serialize_role(r, related, roles_by_id) for r in roles]


def upsert_role(
    db: Session,
    *,
    role_id: int | None,
    faculty_id: uuid.UUID,
    company_id: int,
    title: str,
    domain: str,
    min_cgpa: float,
    max_backlogs: int,
    allowed_branches: list[str],
    ctc_min_lpa: float,
    ctc_max_lpa: float,
    open_seats: int,
    required_skills: list[dict[str, Any]],
) -> dict[str, Any]:
    if not db.get(Company, company_id):
        raise LookupError(f"Company ID {company_id} not found")
    if ctc_max_lpa < ctc_min_lpa:
        raise ValueError("ctc_max_lpa must be >= ctc_min_lpa")

    valid_skill_ids = set(db.scalars(select(Skill.id)).all())
    seen_skills: set[int] = set()
    for req in required_skills:
        sid = int(req["skill_id"])
        if sid in seen_skills:
            raise ValueError(f"Duplicate required skill_id: {sid}")
        seen_skills.add(sid)
        if sid not in valid_skill_ids:
            raise ValueError(f"Unknown skill_id: {sid}")

    if role_id is None:
        role = Role(
            company_id=company_id,
            title=title.strip(),
            domain=domain.strip(),
            min_cgpa=min_cgpa,
            max_backlogs=max_backlogs,
            allowed_branches=[b.strip().upper() for b in allowed_branches if b.strip()],
            ctc_min_lpa=ctc_min_lpa,
            ctc_max_lpa=ctc_max_lpa,
            open_seats=open_seats,
            is_sample=False,
        )
        db.add(role)
        db.flush()
        action = "ROLE_CREATED"
    else:
        role = db.get(Role, role_id)
        if not role:
            raise LookupError(f"Role ID {role_id} not found")
        role.company_id = company_id
        role.title = title.strip()
        role.domain = domain.strip()
        role.min_cgpa = min_cgpa
        role.max_backlogs = max_backlogs
        role.allowed_branches = [b.strip().upper() for b in allowed_branches if b.strip()]
        role.ctc_min_lpa = ctc_min_lpa
        role.ctc_max_lpa = ctc_max_lpa
        role.open_seats = open_seats
        db.query(RoleRequiredSkill).filter(RoleRequiredSkill.role_id == role.id).delete()
        db.flush()
        action = "ROLE_UPDATED"

    for req in required_skills:
        db.add(
            RoleRequiredSkill(
                role_id=role.id,
                skill_id=int(req["skill_id"]),
                min_level=int(req["min_level"]),
                weight=float(req["weight"]),
            )
        )

    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action=action,
        details={"role_id": role.id, "company_id": company_id, "title": role.title},
    )
    db.commit()
    return next(r for r in list_roles_detailed(db) if r["id"] == role.id)


def update_related_roles(
    db: Session,
    *,
    source_role_id: int,
    faculty_id: uuid.UUID,
    edges: list[dict[str, Any]],
) -> dict[str, Any]:
    if not db.get(Role, source_role_id):
        raise LookupError(f"Role ID {source_role_id} not found")
    valid_role_ids = set(db.scalars(select(Role.id)).all())

    seen_targets: set[int] = set()
    for e in edges:
        tid = int(e["target_role_id"])
        if tid == source_role_id:
            raise ValueError("A role cannot be related to itself")
        if tid not in valid_role_ids:
            raise ValueError(f"Unknown target_role_id: {tid}")
        if tid in seen_targets:
            raise ValueError(f"Duplicate target_role_id: {tid}")
        seen_targets.add(tid)

    db.query(RelatedRole).filter(RelatedRole.source_role_id == source_role_id).delete()
    db.flush()
    for e in edges:
        db.add(
            RelatedRole(
                source_role_id=source_role_id,
                target_role_id=int(e["target_role_id"]),
                relation_weight=float(e["relation_weight"]),
                reason=str(e["reason"]).strip(),
            )
        )
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="RELATED_ROLES_UPDATED",
        details={"source_role_id": source_role_id, "edge_count": len(edges)},
    )
    db.commit()
    return next(r for r in list_roles_detailed(db) if r["id"] == source_role_id)


def delete_role(db: Session, *, role_id: int, faculty_id: uuid.UUID) -> None:
    role = db.get(Role, role_id)
    if not role:
        raise LookupError(f"Role ID {role_id} not found")
    title = role.title
    db.delete(role)
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="ROLE_DELETED",
        details={"role_id": role_id, "title": title},
    )
    db.commit()


# ---------------------------------------------------------------------------
# Placement Records CRUD & Consented Import
# ---------------------------------------------------------------------------
def list_placement_records_admin(
    db: Session, *, limit: int = 100, offset: int = 0
) -> list[dict[str, Any]]:
    rows = db.execute(
        select(PlacementRecord, Company.name, Role.title)
        .join(Company, Company.id == PlacementRecord.company_id)
        .join(Role, Role.id == PlacementRecord.role_id)
        .order_by(desc(PlacementRecord.id))
        .limit(limit)
        .offset(offset)
    ).all()
    return [
        {
            "id": pr.id,
            "company_id": pr.company_id,
            "company_name": comp_name,
            "role_id": pr.role_id,
            "role_title": role_title,
            "academic_year": pr.academic_year,
            "branch": pr.branch,
            "package_lpa": pr.package_lpa,
            "selected": pr.selected,
            "consent_given": pr.consent_given,
            "student_display_name": pr.student_display_name,
            "student_roll_label": pr.student_roll_label,
            "is_sample": pr.is_sample,
        }
        for pr, comp_name, role_title in rows
    ]


def create_placement_record(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    company_id: int,
    role_id: int,
    academic_year: int,
    branch: str,
    package_lpa: float,
    selected: bool,
    cgpa: float,
    backlogs: int,
    skill_fit_score: float,
    skill_coverage: float,
    consent_given: bool,
    student_display_name: str | None,
    student_roll_label: str | None,
) -> dict[str, Any]:
    comp = db.get(Company, company_id)
    role = db.get(Role, role_id)
    if not comp or not role or role.company_id != company_id:
        raise ValueError("Invalid company_id / role_id combination")

    rec = PlacementRecord(
        company_id=company_id,
        role_id=role_id,
        academic_year=academic_year,
        branch=branch.strip().upper(),
        package_lpa=package_lpa,
        selected=selected,
        feature_snapshot={
            "cgpa": cgpa,
            "backlogs": backlogs,
            "branch": branch.strip().upper(),
            "skill_fit_score": skill_fit_score,
            "skill_coverage": skill_coverage,
        },
        student_display_name=(student_display_name or "").strip() or None if consent_given else None,
        student_roll_label=(student_roll_label or "").strip().upper() or None if consent_given else None,
        consent_given=consent_given,
        is_sample=False,
    )
    db.add(rec)
    db.flush()
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="PLACEMENT_RECORD_CREATED",
        details={"record_id": rec.id, "company_id": company_id, "role_id": role_id},
    )
    db.commit()
    return {
        "id": rec.id,
        "company_id": rec.company_id,
        "company_name": comp.name,
        "role_id": rec.role_id,
        "role_title": role.title,
        "academic_year": rec.academic_year,
        "branch": rec.branch,
        "package_lpa": rec.package_lpa,
        "selected": rec.selected,
        "consent_given": rec.consent_given,
        "is_sample": rec.is_sample,
    }


def delete_placement_record(db: Session, *, record_id: int, faculty_id: uuid.UUID) -> None:
    rec = db.get(PlacementRecord, record_id)
    if not rec:
        raise LookupError(f"Placement record {record_id} not found")
    db.delete(rec)
    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="PLACEMENT_RECORD_DELETED",
        details={"record_id": record_id},
    )
    db.commit()


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        lower = val.strip().lower()
        if lower in {"true", "1", "yes"}:
            return True
        if lower in {"false", "0", "no", ""}:
            return False
    if isinstance(val, (int, float)) and val in (0, 1):
        return bool(val)
    raise ValueError(f"Invalid boolean value: {val!r}")


def import_placement_records(
    db: Session,
    *,
    faculty_id: uuid.UUID,
    consent_confirmed: bool,
    raw_bytes: bytes | None = None,
    filename: str | None = None,
    json_rows: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    if not consent_confirmed:
        raise PermissionError("consent_confirmed=true is required to import placement records")

    if raw_bytes is not None:
        if len(raw_bytes) > MAX_IMPORT_BYTES:
            raise ValueError(f"Import file exceeds max size limit ({MAX_IMPORT_BYTES // (1024 * 1024)} MB)")
        text_body = raw_bytes.decode("utf-8-sig")
        if (filename or "").lower().endswith(".json") or text_body.lstrip().startswith("["):
            parsed = json.loads(text_body)
            if not isinstance(parsed, list):
                raise ValueError("JSON import payload must be a list of placement record objects")
            rows = parsed
        else:
            reader = csv.DictReader(io.StringIO(text_body))
            rows = list(reader)
    elif json_rows is not None:
        rows = json_rows
    else:
        raise ValueError("Provide a CSV/JSON file or records list")

    if len(rows) > MAX_IMPORT_ROWS:
        raise ValueError(f"Import row count ({len(rows)}) exceeds limit of {MAX_IMPORT_ROWS} rows")

    # Lookup companies and roles once
    companies = {c.name.lower(): c for c in db.scalars(select(Company)).all()}
    roles = db.scalars(select(Role)).all()
    role_lookup = {(r.company_id, r.title.lower()): r for r in roles}

    # Preload existing roll keys to prevent silent overwrites
    existing_keys = {
        (pr.company_id, pr.role_id, pr.academic_year, pr.branch.upper(), pr.student_roll_label.upper())
        for pr in db.scalars(
            select(PlacementRecord).where(PlacementRecord.student_roll_label.is_not(None))
        ).all()
        if pr.student_roll_label
    }

    imported = 0
    rejected_rows: list[dict[str, Any]] = []
    seen_in_batch: set[tuple[int, int, int, str, str]] = set()

    for idx, row in enumerate(rows, start=1):
        try:
            comp_name = str(row.get("company_name", "")).strip()
            role_title = str(row.get("role_title", "")).strip()
            comp = companies.get(comp_name.lower())
            if not comp:
                raise ValueError(f"Unknown company_name '{comp_name}'")
            role = role_lookup.get((comp.id, role_title.lower()))
            if not role:
                raise ValueError(f"Unknown role_title '{role_title}' for '{comp_name}'")

            year = int(row["academic_year"])
            if not (2000 <= year <= 2100):
                raise ValueError("academic_year must be between 2000 and 2100")

            branch = str(row.get("branch", "")).strip().upper()
            if not branch:
                raise ValueError("branch is required")

            pkg = float(row["package_lpa"])
            if pkg < 0:
                raise ValueError("package_lpa must be >= 0")

            selected = _parse_bool(row["selected"])
            cgpa = float(row["cgpa"])
            if not (0.0 <= cgpa <= 10.0):
                raise ValueError("cgpa must be between 0 and 10")

            backlogs = int(row.get("backlogs", 0))
            if backlogs < 0:
                raise ValueError("backlogs must be >= 0")

            fit = float(row.get("skill_fit_score", 0.5))
            cov = float(row.get("skill_coverage", 0.5))
            if not (0.0 <= fit <= 1.0) or not (0.0 <= cov <= 1.0):
                raise ValueError("skill_fit_score and skill_coverage must be in [0, 1]")

            consent_given = _parse_bool(row.get("consent_given", False))
            roll_label = str(row.get("student_roll_label") or "").strip().upper() or None
            display_name = str(row.get("student_display_name") or "").strip() or None

            if roll_label:
                dup_key = (comp.id, role.id, year, branch, roll_label)
                if dup_key in existing_keys or dup_key in seen_in_batch:
                    raise ValueError(f"Duplicate record for roll '{roll_label}' (existing row not overwritten)")
                seen_in_batch.add(dup_key)

            db.add(
                PlacementRecord(
                    company_id=comp.id,
                    role_id=role.id,
                    academic_year=year,
                    branch=branch,
                    package_lpa=pkg,
                    selected=selected,
                    feature_snapshot={
                        "cgpa": cgpa,
                        "backlogs": backlogs,
                        "branch": branch,
                        "skill_fit_score": fit,
                        "skill_coverage": cov,
                    },
                    student_display_name=display_name if consent_given else None,
                    student_roll_label=roll_label if consent_given else None,
                    consent_given=consent_given,
                    is_sample=False,
                )
            )
            imported += 1
        except (KeyError, TypeError, ValueError) as exc:
            rejected_rows.append({"row_number": idx, "reason": str(exc), "raw": row})

    _log_faculty_action(
        db,
        faculty_id=faculty_id,
        action="PLACEMENT_RECORDS_IMPORTED",
        details={
            "imported_count": imported,
            "rejected_count": len(rejected_rows),
            "consent_confirmed": True,
        },
    )
    db.commit()
    return {
        "imported_count": imported,
        "rejected_count": len(rejected_rows),
        "rejected_rows": rejected_rows,
    }


# ---------------------------------------------------------------------------
# Reports & Safe CSV Export
# ---------------------------------------------------------------------------
def get_report_summaries(db: Session, *, group_by: str = "company") -> list[dict[str, Any]]:
    rows = db.execute(
        select(
            Company.name,
            Company.industry,
            Role.title,
            Role.domain,
            PlacementRecord.selected,
            PlacementRecord.package_lpa,
        )
        .join(Company, Company.id == PlacementRecord.company_id)
        .join(Role, Role.id == PlacementRecord.role_id)
    ).all()

    buckets: dict[tuple[str, ...], dict[str, Any]] = {}
    for comp_name, industry, role_title, domain, selected, pkg in rows:
        key = (comp_name,) if group_by == "company" else (comp_name, role_title)
        if key not in buckets:
            buckets[key] = {
                "company_name": comp_name,
                "industry_or_domain": industry if group_by == "company" else domain,
                "role_title": None if group_by == "company" else role_title,
                "total_candidates": 0,
                "selected_count": 0,
                "unselected_count": 0,
                "selected_packages": [],
            }
        b = buckets[key]
        b["total_candidates"] += 1
        if selected:
            b["selected_count"] += 1
            b["selected_packages"].append(float(pkg))
        else:
            b["unselected_count"] += 1

    out = []
    for b in buckets.values():
        pkgs = b.pop("selected_packages")
        tot = b["total_candidates"]
        b["selection_rate_pct"] = round((b["selected_count"] / tot) * 100.0, 1) if tot else 0.0
        b["avg_package_lpa"] = round(sum(pkgs) / len(pkgs), 2) if pkgs else 0.0
        b["median_package_lpa"] = round(statistics.median(pkgs), 2) if pkgs else 0.0
        b["max_package_lpa"] = round(max(pkgs), 2) if pkgs else 0.0
        out.append(b)

    out.sort(key=lambda r: (-r["selected_count"], r["company_name"], r["role_title"] or ""))
    return out


def export_placement_report_csv(db: Session, *, group_by: str = "company") -> str:
    rows = get_report_summaries(db, group_by=group_by)
    buf = io.StringIO()
    writer = csv.writer(buf)

    if group_by == "company":
        writer.writerow(
            [
                "Company",
                "Industry",
                "Total Candidates",
                "Selected",
                "Unselected",
                "Selection Rate (%)",
                "Avg CTC (LPA)",
                "Median CTC (LPA)",
                "Max CTC (LPA)",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    sanitize_csv_cell(r["company_name"]),
                    sanitize_csv_cell(r["industry_or_domain"]),
                    r["total_candidates"],
                    r["selected_count"],
                    r["unselected_count"],
                    r["selection_rate_pct"],
                    r["avg_package_lpa"],
                    r["median_package_lpa"],
                    r["max_package_lpa"],
                ]
            )
    else:
        writer.writerow(
            [
                "Company",
                "Role",
                "Domain",
                "Total Candidates",
                "Selected",
                "Unselected",
                "Selection Rate (%)",
                "Avg CTC (LPA)",
                "Median CTC (LPA)",
                "Max CTC (LPA)",
            ]
        )
        for r in rows:
            writer.writerow(
                [
                    sanitize_csv_cell(r["company_name"]),
                    sanitize_csv_cell(r["role_title"]),
                    sanitize_csv_cell(r["industry_or_domain"]),
                    r["total_candidates"],
                    r["selected_count"],
                    r["unselected_count"],
                    r["selection_rate_pct"],
                    r["avg_package_lpa"],
                    r["median_package_lpa"],
                    r["max_package_lpa"],
                ]
            )
    return buf.getvalue()
