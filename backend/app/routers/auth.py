import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.deps import _extract_token, get_current_user, verify_csrf
from app.core.rate_limit import rate_limiter
from app.core.security import (
    AUTH_COOKIE_NAME,
    CSRF_COOKIE_NAME,
    create_access_token,
    decode_access_token,
    generate_csrf_token,
    hash_invite_token,
    hash_password,
    is_demo_account,
    should_use_secure_cookie,
    verify_password,
)
from app.db.models import AuditLog, FacultyInvite, StudentProfile, User
from app.db.session import get_db, with_db_retry

router = APIRouter(prefix="/api/auth", tags=["auth"])


class StudentRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=200)
    roll_number: str = Field(min_length=3, max_length=64)
    branch: str = Field(min_length=2, max_length=32)
    graduation_year: int = Field(ge=2020, le=2035)
    cgpa: float = Field(ge=0.0, le=10.0)
    active_backlogs: int = Field(default=0, ge=0, le=20)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class AcceptInviteRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    full_name: str = Field(min_length=2, max_length=200)
    password: str = Field(min_length=8, max_length=128)


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    if forwarded:
        return forwarded
    return request.client.host if request.client else "unknown"


def _set_auth_cookies(
    *,
    request: Request,
    response: Response,
    token: str,
    settings: Settings,
) -> str:
    secure = should_use_secure_cookie(request, settings)
    csrf_token = generate_csrf_token(settings)
    max_age = settings.JWT_EXPIRE_MINUTES * 60
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=secure,
        max_age=max_age,
        path="/",
    )
    return csrf_token


def _user_payload(user: User) -> dict:
    return {
        "id": str(user.id),
        "email": user.email,
        "role": user.role,
        "full_name": user.full_name,
    }


@router.get("/csrf")
def get_csrf_token(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
):
    csrf_token = generate_csrf_token(settings)
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        httponly=False,
        samesite="lax",
        secure=should_use_secure_cookie(request, settings),
        max_age=settings.JWT_EXPIRE_MINUTES * 60,
        path="/",
    )
    return {"csrf_token": csrf_token}


@router.get("/config")
def get_auth_public_config(settings: Annotated[Settings, Depends(get_settings)]):
    return {
        "demo_mode": settings.DEMO_MODE,
        "student_signup_enabled": len(settings.allowed_student_domains) > 0,
        "allowed_student_domains": settings.allowed_student_domains,
    }


@router.post("/student/register", status_code=status.HTTP_201_CREATED)
def register_student(
    payload: StudentRegisterRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    allowed_domains = settings.allowed_student_domains
    if not allowed_domains:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Student signup is disabled until ALLOWED_STUDENT_EMAIL_DOMAINS is configured",
        )

    normalized_email = payload.email.strip().lower()
    domain = normalized_email.rsplit("@", 1)[-1]
    if domain not in allowed_domains:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email domain is not permitted for student signup",
        )

    if db.scalar(select(User.id).where(User.email == normalized_email)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    normalized_roll = payload.roll_number.strip().upper()
    if db.scalar(select(StudentProfile.id).where(StudentProfile.roll_number == normalized_roll)):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Roll number is already registered")

    # Never accept role from request body; student signup ALWAYS creates role="student"
    user = User(
        id=uuid.uuid4(),
        email=normalized_email,
        password_hash=hash_password(payload.password),
        role="student",
        full_name=payload.full_name.strip(),
        is_active=True,
    )
    db.add(user)
    db.flush()

    profile = StudentProfile(
        id=uuid.uuid4(),
        user_id=user.id,
        roll_number=normalized_roll,
        branch=payload.branch.strip().upper(),
        graduation_year=payload.graduation_year,
        cgpa=payload.cgpa,
        active_backlogs=payload.active_backlogs,
        interests=[],
        is_sample=False,
    )
    db.add(profile)
    db.commit()

    token = create_access_token(subject=str(user.id), role=user.role, settings=settings)
    csrf_token = _set_auth_cookies(request=request, response=response, token=token, settings=settings)
    return {
        "user": _user_payload(user),
        "access_token": token,
        "csrf_token": csrf_token,
    }


def _authenticate_role(
    *,
    expected_role: str,
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session,
    settings: Settings,
) -> dict:
    normalized_email = payload.email.strip().lower()
    rate_limiter.check(
        scope="login",
        key=f"{_client_key(request)}:{normalized_email}",
        limit=settings.LOGIN_RATE_LIMIT_ATTEMPTS,
        window_seconds=settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
    )

    def _lookup(s: Session):
        u = s.scalar(select(User).where(User.email == normalized_email))
        if not u:
            return None, False
        is_sample = bool(
            s.scalar(select(StudentProfile.is_sample).where(StudentProfile.user_id == u.id))
        )
        return u, is_sample

    user, is_sample_profile = with_db_retry(db, _lookup)

    generic_err = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid email or password",
    )

    if not user or not user.is_active or user.role != expected_role:
        raise generic_err

    if not verify_password(payload.password, user.password_hash):
        raise generic_err

    if is_demo_account(user.email, is_sample_profile=is_sample_profile) and not settings.DEMO_MODE:
        raise generic_err

    token = create_access_token(subject=str(user.id), role=user.role, settings=settings)
    csrf_token = _set_auth_cookies(request=request, response=response, token=token, settings=settings)
    return {
        "user": _user_payload(user),
        "access_token": token,
        "csrf_token": csrf_token,
    }


@router.post("/student/login")
def login_student(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    return _authenticate_role(
        expected_role="student",
        payload=payload,
        request=request,
        response=response,
        db=db,
        settings=settings,
    )


@router.post("/faculty/login")
def login_faculty(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    return _authenticate_role(
        expected_role="faculty",
        payload=payload,
        request=request,
        response=response,
        db=db,
        settings=settings,
    )


@router.post("/faculty/accept-invite", status_code=status.HTTP_201_CREATED)
def accept_faculty_invite(
    payload: AcceptInviteRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    token_hash = hash_invite_token(payload.token.strip())
    invite = db.scalar(select(FacultyInvite).where(FacultyInvite.token_hash == token_hash))
    now = datetime.now(UTC)

    if not invite or invite.used_at is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or already used invite token",
        )
    expires_at = invite.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)
    if expires_at <= now:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invite token has expired",
        )

    if db.scalar(select(User.id).where(User.email == invite.email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        id=uuid.uuid4(),
        email=invite.email,
        password_hash=hash_password(payload.password),
        role="faculty",
        full_name=payload.full_name.strip(),
        is_active=True,
    )
    db.add(user)
    invite.used_at = now
    db.flush()
    db.add(
        AuditLog(
            actor_user_id=user.id,
            action="FACULTY_INVITE_ACCEPTED",
            details={"invite_id": invite.id, "email": invite.email},
        )
    )
    db.commit()

    access_token = create_access_token(subject=str(user.id), role=user.role, settings=settings)
    csrf_token = _set_auth_cookies(
        request=request, response=response, token=access_token, settings=settings
    )
    return {
        "user": _user_payload(user),
        "access_token": access_token,
        "csrf_token": csrf_token,
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    _: Annotated[None, Depends(verify_csrf)],
):
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


@router.get("/me")
def get_me(
    current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    return {
        **_user_payload(current_user),
        "demo_mode": settings.DEMO_MODE,
    }


@router.get("/session")
def get_session_state(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
):
    """Non-erroring session probe for public UI navbar (avoids 401 console noise)."""
    import jwt

    token = _extract_token(request)
    if not token:
        return {"authenticated": False, "user": None}
    try:
        payload = decode_access_token(token, settings)
        user_id = uuid.UUID(str(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return {"authenticated": False, "user": None}
    user = with_db_retry(db, lambda s: s.get(User, user_id))
    if not user or not user.is_active:
        return {"authenticated": False, "user": None}
    return {
        "authenticated": True,
        "user": {**_user_payload(user), "demo_mode": settings.DEMO_MODE},
    }


def make_invite_expiry(hours: int = 48) -> datetime:
    return datetime.now(UTC) + timedelta(hours=hours)
