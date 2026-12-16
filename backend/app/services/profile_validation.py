from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Skill


def validate_project_tech_tags(db: Session, tech_tags: list[str]) -> list[str]:
    """
    Validate project tech_tags against canonical skills.name rows.
    Returns canonical skill names or raises ValueError if unknown tags are supplied.
    """
    if not tech_tags:
        return []
    skills = db.scalars(select(Skill.name)).all()
    lookup = {name.lower(): name for name in skills}

    canonical: list[str] = []
    invalid: list[str] = []
    for raw_tag in tech_tags:
        key = raw_tag.strip().lower()
        if not key:
            continue
        if key in lookup:
            if lookup[key] not in canonical:
                canonical.append(lookup[key])
        else:
            invalid.append(raw_tag)

    if invalid:
        raise ValueError(f"Unknown project tech_tags not found in skills catalog: {', '.join(invalid)}")
    return canonical
