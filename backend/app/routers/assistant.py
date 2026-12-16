from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.deps import require_student_csrf
from app.core.rate_limit import rate_limiter
from app.db.models import User
from app.db.session import get_db, with_db_retry
from app.services.rag_assistant import answer_interview_question

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class AssistantAskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    company_id: int | None = Field(default=None, ge=1)
    role_id: int | None = Field(default=None, ge=1)


@router.post("/ask")
def ask_assistant(
    payload: AssistantAskRequest,
    student_user: Annotated[User, Depends(require_student_csrf)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    rate_limiter.check(
        scope="assistant",
        key=str(student_user.id),
        limit=10,
        window_seconds=60,
    )
    try:
        return with_db_retry(
            db,
            lambda s: answer_interview_question(
                s,
                student_user_id=student_user.id,
                question=payload.question,
                company_id=payload.company_id,
                role_id=payload.role_id,
                settings=settings,
            ),
        )
    except LookupError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
