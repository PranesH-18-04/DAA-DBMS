import uuid
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import (
    AUTH_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    decode_access_token,
    verify_csrf_token_pair,
)
from app.db.models import User
from app.db.session import get_db, with_db_retry


def _extract_token(request: Request) -> str | None:
    cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
    if cookie_token:
        return cookie_token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip() or None
    return None


def verify_csrf(request: Request) -> None:
    """
    Enforce double-submit CSRF on state-changing routes whenever cookie auth is used.
    Bearer-only API requests without an auth cookie do not require CSRF cookies.
    """
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return

    has_auth_cookie = bool(request.cookies.get(AUTH_COOKIE_NAME))
    has_bearer = request.headers.get("Authorization", "").lower().startswith("bearer ")
    if not has_auth_cookie and has_bearer:
        return
    if not has_auth_cookie and not has_bearer:
        return

    cookie_csrf = request.cookies.get(CSRF_COOKIE_NAME)
    header_csrf = request.headers.get(CSRF_HEADER_NAME)
    if not verify_csrf_token_pair(cookie_csrf, header_csrf):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF token missing or invalid",
        )


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    try:
        payload = decode_access_token(token, settings)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials",
        ) from exc

    user = with_db_retry(db, lambda s: s.get(User, user_id))
    if not user or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired credentials",
        )
    return user


def require_student(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if current_user.role != "student":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student access required",
        )
    return current_user


def require_faculty(
    current_user: Annotated[User, Depends(get_current_user)],
) -> User:
    if current_user.role != "faculty":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Faculty access required",
        )
    return current_user


def require_student_csrf(
    request: Request,
    student: Annotated[User, Depends(require_student)],
) -> User:
    verify_csrf(request)
    return student


def require_faculty_csrf(
    request: Request,
    faculty: Annotated[User, Depends(require_faculty)],
) -> User:
    verify_csrf(request)
    return faculty
