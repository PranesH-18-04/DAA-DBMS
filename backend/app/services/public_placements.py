from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import SystemSetting


def is_public_identity_enabled(db: Session) -> bool:
    setting = db.get(SystemSetting, "show_student_names_public")
    if not setting or not isinstance(setting.value, dict):
        return False
    return bool(setting.value.get("enabled", False))


def get_public_placements_records(
    db: Session,
    *,
    year: int | None = None,
    branch: str | None = None,
    company: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> dict[str, Any]:
    """
    Reads strictly from the `public_placements` SQL view (selected = true only).
    Never exposes CGPA, backlogs, email, feature_snapshot, or selected=false rows.
    Student name/roll label are omitted unless BOTH faculty toggle and consent_given are true.
    """
    show_names = is_public_identity_enabled(db)

    where_clauses = ["1=1"]
    params: dict[str, Any] = {"limit": limit, "offset": offset}
    if year is not None:
        where_clauses.append("academic_year = :year")
        params["year"] = year
    if branch:
        where_clauses.append("UPPER(branch) = :branch")
        params["branch"] = branch.strip().upper()
    if company:
        where_clauses.append("LOWER(company_name) LIKE :company")
        params["company"] = f"%{company.strip().lower()}%"

    where_sql = " AND ".join(where_clauses)
    sql = text(
        f"""
        SELECT
            id,
            company_id,
            company_name,
            industry,
            role_id,
            role_title,
            domain,
            ctc_min_lpa,
            ctc_max_lpa,
            academic_year,
            branch,
            package_lpa,
            consent_given,
            student_display_name,
            student_roll_label,
            is_sample,
            created_at
        FROM public_placements
        WHERE {where_sql}
        ORDER BY academic_year DESC, package_lpa DESC, id ASC
        LIMIT :limit OFFSET :offset
        """
    )
    rows = db.execute(sql, params).mappings().all()

    records = []
    for row in rows:
        item = {
            "id": row["id"],
            "company_id": row["company_id"],
            "company_name": row["company_name"],
            "industry": row["industry"],
            "role_id": row["role_id"],
            "role_title": row["role_title"],
            "domain": row["domain"],
            "ctc_min_lpa": row["ctc_min_lpa"],
            "ctc_max_lpa": row["ctc_max_lpa"],
            "academic_year": row["academic_year"],
            "branch": row["branch"],
            "package_lpa": row["package_lpa"],
            "is_sample": bool(row["is_sample"]),
        }
        if show_names and row["consent_given"]:
            item["student_display_name"] = row["student_display_name"]
            item["student_roll_label"] = row["student_roll_label"]
        records.append(item)

    return {
        "show_student_names_public": show_names,
        "contains_sample_data": any(r["is_sample"] for r in records),
        "records": records,
    }


def get_public_placements_summary(
    db: Session,
    *,
    year: int | None = None,
    branch: str | None = None,
) -> dict[str, Any]:
    """Aggregate KPIs and branch/company charts strictly from the `public_placements` SQL view."""
    where_clauses = ["1=1"]
    params: dict[str, Any] = {}
    if year is not None:
        where_clauses.append("academic_year = :year")
        params["year"] = year
    if branch:
        where_clauses.append("UPPER(branch) = :branch")
        params["branch"] = branch.strip().upper()
    where_sql = " AND ".join(where_clauses)

    kpi_sql = text(
        f"""
        SELECT
            COUNT(*)::int AS total_offers,
            COUNT(DISTINCT company_id)::int AS total_companies,
            COALESCE(ROUND(AVG(package_lpa)::numeric, 2), 0)::float AS avg_package_lpa,
            COALESCE(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY package_lpa), 0)::float AS median_package_lpa,
            COALESCE(MAX(package_lpa), 0)::float AS highest_package_lpa,
            BOOL_OR(is_sample) AS contains_sample_data
        FROM public_placements
        WHERE {where_sql}
        """
    )
    kpi_row = db.execute(kpi_sql, params).mappings().one()

    branch_sql = text(
        f"""
        SELECT
            branch,
            COUNT(*)::int AS offers,
            ROUND(AVG(package_lpa)::numeric, 2)::float AS avg_lpa
        FROM public_placements
        WHERE {where_sql}
        GROUP BY branch
        ORDER BY offers DESC, branch ASC
        """
    )
    branch_rows = [dict(r) for r in db.execute(branch_sql, params).mappings().all()]

    year_sql = text(
        f"""
        SELECT
            academic_year,
            COUNT(*)::int AS offers,
            ROUND(AVG(package_lpa)::numeric, 2)::float AS avg_lpa,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY package_lpa)::numeric, 2)::float AS median_lpa
        FROM public_placements
        WHERE {where_sql}
        GROUP BY academic_year
        ORDER BY academic_year ASC
        """
    )
    year_rows = [dict(r) for r in db.execute(year_sql, params).mappings().all()]

    company_sql = text(
        f"""
        SELECT
            company_name,
            role_title,
            STRING_AGG(DISTINCT branch, ', ' ORDER BY branch) AS branches,
            COUNT(*)::int AS offers,
            ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY package_lpa)::numeric, 2)::float AS median_lpa,
            MIN(ctc_min_lpa)::float AS ctc_min_lpa,
            MAX(ctc_max_lpa)::float AS ctc_max_lpa
        FROM public_placements
        WHERE {where_sql}
        GROUP BY company_name, role_title
        ORDER BY offers DESC, median_lpa DESC
        """
    )
    company_rows = [dict(r) for r in db.execute(company_sql, params).mappings().all()]

    return {
        "show_student_names_public": is_public_identity_enabled(db),
        "contains_sample_data": bool(kpi_row["contains_sample_data"]),
        "kpis": {
            "total_offers": kpi_row["total_offers"],
            "total_companies": kpi_row["total_companies"],
            "avg_package_lpa": kpi_row["avg_package_lpa"],
            "median_package_lpa": round(float(kpi_row["median_package_lpa"]), 2),
            "highest_package_lpa": kpi_row["highest_package_lpa"],
        },
        "branch_breakdown": branch_rows,
        "year_trends": year_rows,
        "company_role_offers": company_rows,
    }


def get_public_companies(db: Session) -> list[dict[str, Any]]:
    """Aggregate available companies/roles from the public_placements view."""
    sql = text(
        """
        SELECT
            company_id,
            company_name,
            industry,
            COUNT(*)::int AS total_offers,
            BOOL_OR(is_sample) AS is_sample
        FROM public_placements
        GROUP BY company_id, company_name, industry
        ORDER BY total_offers DESC, company_name ASC
        """
    )
    return [dict(r) for r in db.execute(sql).mappings().all()]
