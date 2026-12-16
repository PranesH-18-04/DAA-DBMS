import json
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.rate_limit import rate_limiter
from app.core.security import hash_password
from app.db.models import (
    AuditLog,
    Company,
    FacultyInvite,
    PlacementRecord,
    Role,
    StudentProfile,
    SystemSetting,
    User,
)
from app.db.session import get_db
from app.main import app


# Allow PostgreSQL JSONB/ARRAY columns to compile and round-trip cleanly in SQLite tests
@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(element, compiler, **kw):
    return "TEXT"


@compiles(ARRAY, "sqlite")
def _compile_array_sqlite(element, compiler, **kw):
    return "TEXT"


_orig_array_bind = ARRAY.bind_processor
_orig_array_result = ARRAY.result_processor
_orig_jsonb_bind = JSONB.bind_processor
_orig_jsonb_result = JSONB.result_processor


def _sqlite_array_bind(self, dialect):
    if dialect.name == "sqlite":
        return lambda val: json.dumps(val) if val is not None else None
    return _orig_array_bind(self, dialect)


def _sqlite_array_result(self, dialect, coltype):
    if dialect.name == "sqlite":
        return lambda val: json.loads(val) if isinstance(val, str) else val
    return _orig_array_result(self, dialect, coltype)


def _sqlite_jsonb_bind(self, dialect):
    if dialect.name == "sqlite":
        return lambda val: json.dumps(val) if val is not None else None
    return _orig_jsonb_bind(self, dialect)


def _sqlite_jsonb_result(self, dialect, coltype):
    if dialect.name == "sqlite":
        return lambda val: json.loads(val) if isinstance(val, str) else val
    return _orig_jsonb_result(self, dialect, coltype)


ARRAY.bind_processor = _sqlite_array_bind
ARRAY.result_processor = _sqlite_array_result
JSONB.bind_processor = _sqlite_jsonb_bind
JSONB.result_processor = _sqlite_jsonb_result


@pytest.fixture()
def phase2_client():
    rate_limiter.reset()
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    # Create tables needed for Phase 2 auth, invites, privacy, audit, and public view
    for tbl in [
        User.__table__,
        FacultyInvite.__table__,
        StudentProfile.__table__,
        Company.__table__,
        Role.__table__,
        PlacementRecord.__table__,
        SystemSetting.__table__,
        AuditLog.__table__,
    ]:
        tbl.create(bind=engine)

    with engine.begin() as conn:
        conn.execute(
            text(
                """
                CREATE VIEW public_placements AS
                SELECT
                    pr.id,
                    pr.company_id,
                    c.name AS company_name,
                    c.industry,
                    pr.role_id,
                    r.title AS role_title,
                    r.domain,
                    r.ctc_min_lpa,
                    r.ctc_max_lpa,
                    pr.academic_year,
                    pr.branch,
                    pr.package_lpa,
                    pr.consent_given,
                    CASE WHEN pr.consent_given = 1 THEN pr.student_display_name ELSE NULL END AS student_display_name,
                    CASE WHEN pr.consent_given = 1 THEN pr.student_roll_label ELSE NULL END AS student_roll_label,
                    pr.is_sample,
                    pr.created_at
                FROM placement_records pr
                JOIN companies c ON c.id = pr.company_id
                JOIN roles r ON r.id = pr.role_id
                WHERE pr.selected = 1
                """
            )
        )

    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        faculty = User(
            id=uuid.uuid4(),
            email="faculty@placewise.edu",
            password_hash=hash_password("FacultyDemo123!"),
            role="faculty",
            full_name="Dr. Ananya Rao",
            is_active=True,
        )
        demo_student = User(
            id=uuid.uuid4(),
            email="student01@placewise.edu",
            password_hash=hash_password("StudentDemo123!"),
            role="student",
            full_name="Aarav Sharma",
            is_active=True,
        )
        db.add_all([faculty, demo_student])
        db.flush()
        db.add(
            StudentProfile(
                id=uuid.uuid4(),
                user_id=demo_student.id,
                roll_number="22CSE001",
                branch="CSE",
                graduation_year=2026,
                cgpa=8.6,
                active_backlogs=0,
                interests=[],
                is_sample=True,
            )
        )
        comp = Company(id=1, name="Atlassian", industry="Software", is_sample=True)
        db.add(comp)
        db.flush()
        role = Role(
            id=1,
            company_id=1,
            title="Software Engineer",
            domain="Backend",
            min_cgpa=7.5,
            max_backlogs=0,
            allowed_branches=["CSE", "IT"],
            ctc_min_lpa=28.0,
            ctc_max_lpa=34.0,
            open_seats=5,
            is_sample=True,
        )
        db.add(role)
        db.flush()
        db.add_all(
            [
                # Selected + consented
                PlacementRecord(
                    id=1,
                    company_id=1,
                    role_id=1,
                    academic_year=2026,
                    branch="CSE",
                    package_lpa=32.0,
                    selected=True,
                    feature_snapshot={"cgpa": 9.3, "email": "consented@placewise.edu", "phone": "9876543210"},
                    student_display_name="Consented Graduate",
                    student_roll_label="21CSE007",
                    consent_given=True,
                    is_sample=True,
                ),
                # Selected + NOT consented
                PlacementRecord(
                    id=2,
                    company_id=1,
                    role_id=1,
                    academic_year=2026,
                    branch="IT",
                    package_lpa=29.0,
                    selected=True,
                    feature_snapshot={"cgpa": 8.4, "email": "private@placewise.edu"},
                    student_display_name="Private Graduate",
                    student_roll_label="21IT019",
                    consent_given=False,
                    is_sample=True,
                ),
                # Unselected
                PlacementRecord(
                    id=3,
                    company_id=1,
                    role_id=1,
                    academic_year=2026,
                    branch="CSE",
                    package_lpa=30.0,
                    selected=False,
                    feature_snapshot={"cgpa": 6.8},
                    student_display_name="Not Selected",
                    student_roll_label="21CSE099",
                    consent_given=True,
                    is_sample=True,
                ),
            ]
        )
        db.add(SystemSetting(key="show_student_names_public", value={"enabled": False}))
        db.commit()

    # Patch SystemSetting JSON string vs dict reading in SQLite test
    test_settings = Settings(_env_file=None, DEMO_MODE=True)

    def override_get_db():
        with Session() as db:
            yield db

    def override_get_settings():
        return test_settings

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings
    try:
        yield TestClient(app), test_settings, Session
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_student_signup_ignores_role_enforces_domain_and_password_min(phase2_client):
    client, _, _ = phase2_client

    # Short password rejected (422)
    short_pw = client.post(
        "/api/auth/student/register",
        json={
            "email": "newstudent@placewise.edu",
            "password": "short",
            "full_name": "New Student",
            "roll_number": "23CSE101",
            "branch": "CSE",
            "graduation_year": 2027,
            "cgpa": 8.2,
            "active_backlogs": 0,
        },
    )
    assert short_pw.status_code == 422

    # Disallowed email domain rejected (403)
    bad_domain = client.post(
        "/api/auth/student/register",
        json={
            "email": "outsider@gmail.com",
            "password": "StrongPassword1!",
            "full_name": "Outsider",
            "roll_number": "23CSE102",
            "branch": "CSE",
            "graduation_year": 2027,
            "cgpa": 8.2,
            "active_backlogs": 0,
        },
    )
    assert bad_domain.status_code == 403

    # Attempting role escalation in request body STILL creates role="student"
    ok = client.post(
        "/api/auth/student/register",
        json={
            "email": "fresh@placewise.edu",
            "password": "StrongPassword1!",
            "full_name": "Fresh Student",
            "roll_number": "23CSE103",
            "branch": "CSE",
            "graduation_year": 2027,
            "cgpa": 8.5,
            "active_backlogs": 0,
            "role": "faculty",
        },
    )
    assert ok.status_code == 201
    assert ok.json()["user"]["role"] == "student"


def test_generic_login_errors_and_demo_mode_flag(phase2_client):
    client, test_settings, _ = phase2_client

    r1 = client.post(
        "/api/auth/student/login",
        json={"email": "nobody@placewise.edu", "password": "wrong"},
    )
    r2 = client.post(
        "/api/auth/student/login",
        json={"email": "student01@placewise.edu", "password": "WrongPassword!"},
    )
    r3 = client.post(
        "/api/auth/faculty/login",
        json={"email": "student01@placewise.edu", "password": "StudentDemo123!"},
    )
    assert r1.status_code == r2.status_code == r3.status_code == 401
    assert r1.json()["detail"] == r2.json()["detail"] == r3.json()["detail"] == "Invalid email or password"

    # Demo accounts work when DEMO_MODE=True
    ok_demo = client.post(
        "/api/auth/faculty/login",
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert ok_demo.status_code == 200

    # Turn DEMO_MODE=False -> seeded demo accounts must be rejected
    test_settings.DEMO_MODE = False
    blocked_stu = client.post(
        "/api/auth/student/login",
        json={"email": "student01@placewise.edu", "password": "StudentDemo123!"},
    )
    blocked_fac = client.post(
        "/api/auth/faculty/login",
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert blocked_stu.status_code == 401
    assert blocked_fac.status_code == 401
    assert blocked_stu.json()["detail"] == "Invalid email or password"


def test_cookie_attributes_and_csrf_double_submit(phase2_client):
    client, _, _ = phase2_client

    # Login sets HttpOnly + SameSite=Lax; not Secure on localhost
    login_resp = client.post(
        "/api/auth/faculty/login",
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert login_resp.status_code == 200
    set_cookies = login_resp.headers.get_list("set-cookie")
    auth_cookie_hdr = next(c for c in set_cookies if c.startswith("pw_access_token="))
    assert "HttpOnly" in auth_cookie_hdr
    assert "SameSite=lax" in auth_cookie_hdr or "samesite=lax" in auth_cookie_hdr.lower()
    assert "Secure" not in auth_cookie_hdr

    # Non-localhost Host sets Secure flag
    prod_resp = client.post(
        "/api/auth/faculty/login",
        headers={"Host": "placewise.vercel.app"},
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert prod_resp.status_code == 200
    prod_auth_hdr = next(
        c for c in prod_resp.headers.get_list("set-cookie") if c.startswith("pw_access_token=")
    )
    assert "Secure" in prod_auth_hdr

    # Re-login on localhost so TestClient sends non-Secure cookie over http://testserver
    local_relogin = client.post(
        "/api/auth/faculty/login",
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert local_relogin.status_code == 200

    # State-changing route via cookie WITHOUT X-CSRF-Token -> 403
    no_csrf = client.put(
        "/api/faculty/settings/privacy",
        json={"show_student_names_public": True},
    )
    assert no_csrf.status_code == 403

    # State-changing route via cookie WITH mismatched X-CSRF-Token -> 403
    bad_csrf = client.put(
        "/api/faculty/settings/privacy",
        headers={"X-CSRF-Token": "wrong-token"},
        json={"show_student_names_public": True},
    )
    assert bad_csrf.status_code == 403

    # State-changing route WITH matching double-submit CSRF -> 200
    csrf_val = client.cookies.get("pw_csrf")
    good_csrf = client.put(
        "/api/faculty/settings/privacy",
        headers={"X-CSRF-Token": csrf_val},
        json={"show_student_names_public": True},
    )
    assert good_csrf.status_code == 200
    assert good_csrf.json()["show_student_names_public"] is True

    # Logout via cookie auth ALSO requires CSRF
    bad_logout = client.post("/api/auth/logout")
    assert bad_logout.status_code == 403
    good_logout = client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf_val})
    assert good_logout.status_code == 200


def test_cross_role_access_and_unauthenticated_401(phase2_client):
    client, _, _ = phase2_client

    # Unauthenticated protected routes -> 401
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/faculty/settings/privacy").status_code == 401
    assert client.put("/api/faculty/settings/privacy", json={"show_student_names_public": True}).status_code == 401
    assert client.get("/api/student/me").status_code == 401

    # Student token on /api/faculty/* -> 403
    stu_login = client.post(
        "/api/auth/student/login",
        json={"email": "student01@placewise.edu", "password": "StudentDemo123!"},
    )
    assert stu_login.status_code == 200
    stu_csrf = stu_login.json()["csrf_token"]

    assert client.get("/api/faculty/settings/privacy").status_code == 403
    assert (
        client.put(
            "/api/faculty/settings/privacy",
            headers={"X-CSRF-Token": stu_csrf},
            json={"show_student_names_public": True},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/faculty/invite",
            headers={"X-CSRF-Token": stu_csrf},
            json={"email": "newfac@placewise.edu"},
        ).status_code
        == 403
    )

    # Faculty token on /api/student/* -> 403
    fac_login = client.post(
        "/api/auth/faculty/login",
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert fac_login.status_code == 200
    assert client.get("/api/student/me").status_code == 403


def test_login_rate_limit_lockout_and_recovery(phase2_client):
    client, test_settings, _ = phase2_client
    fake_now = [1000.0]
    original_time_fn = rate_limiter._time_fn
    rate_limiter._time_fn = lambda: fake_now[0]
    rate_limiter.reset()
    try:
        for _ in range(test_settings.LOGIN_RATE_LIMIT_ATTEMPTS):
            r = client.post(
                "/api/auth/student/login",
                json={"email": "student01@placewise.edu", "password": "bad"},
            )
            assert r.status_code == 401

        # 6th attempt triggers 429 lockout
        locked = client.post(
            "/api/auth/student/login",
            json={"email": "student01@placewise.edu", "password": "StudentDemo123!"},
        )
        assert locked.status_code == 429
        assert int(locked.headers["Retry-After"]) >= 1

        # Advance clock past window -> recovery succeeds
        fake_now[0] += test_settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS + 1
        recovered = client.post(
            "/api/auth/student/login",
            json={"email": "student01@placewise.edu", "password": "StudentDemo123!"},
        )
        assert recovered.status_code == 200
    finally:
        rate_limiter._time_fn = original_time_fn
        rate_limiter.reset()


def test_faculty_invite_flow_and_privacy_toggle_audit_log(phase2_client):
    client, _, _ = phase2_client

    # Faculty logs in & creates invite
    fac = client.post(
        "/api/auth/faculty/login",
        json={"email": "faculty@placewise.edu", "password": "FacultyDemo123!"},
    )
    assert fac.status_code == 200
    fac_token = fac.json()["access_token"]
    bearer = {"Authorization": f"Bearer {fac_token}"}

    # Clear cookies to test pure Bearer path too
    client.cookies.clear()
    inv = client.post(
        "/api/faculty/invite",
        headers=bearer,
        json={"email": "prof.new@placewise.edu"},
    )
    assert inv.status_code == 201
    invite_token = inv.json()["invite_token"]

    # Accept invite creates role="faculty"
    acc = client.post(
        "/api/auth/faculty/accept-invite",
        json={
            "token": invite_token,
            "full_name": "Prof. New Faculty",
            "password": "FacultyStrongPass9!",
        },
    )
    assert acc.status_code == 201
    assert acc.json()["user"]["role"] == "faculty"

    # Reusing same invite token fails
    reuse = client.post(
        "/api/auth/faculty/accept-invite",
        json={
            "token": invite_token,
            "full_name": "Prof. Replay",
            "password": "FacultyStrongPass9!",
        },
    )
    assert reuse.status_code == 400

    # Privacy toggle OFF (default): neither consented nor unconsented names appear
    off_resp = client.get("/api/public/placements/records")
    assert off_resp.status_code == 200
    off_txt = json.dumps(off_resp.json())
    assert "Consented Graduate" not in off_txt
    assert "Private Graduate" not in off_txt
    assert "Not Selected" not in off_txt

    # Toggle privacy ON -> audit_logs entry written; ONLY consented name appears; no CGPA/email/phone
    new_csrf = acc.json()["csrf_token"]
    on_toggle = client.put(
        "/api/faculty/settings/privacy",
        headers={"X-CSRF-Token": new_csrf},
        json={"show_student_names_public": True},
    )
    assert on_toggle.status_code == 200

    logs_resp = client.get("/api/faculty/audit-logs")
    assert logs_resp.status_code == 200
    actions = [row["action"] for row in logs_resp.json()["logs"]]
    assert "UPDATE_PUBLIC_PRIVACY_SETTING" in actions

    on_resp = client.get("/api/public/placements/records")
    assert on_resp.status_code == 200
    on_data = on_resp.json()
    on_txt = json.dumps(on_data)

    assert len(on_data["records"]) == 2
    assert "Consented Graduate" in on_txt
    assert "21CSE007" in on_txt
    assert "Private Graduate" not in on_txt
    assert "21IT019" not in on_txt
    assert "Not Selected" not in on_txt
    for pii in ["9.3", "8.4", "6.8", "cgpa", "consented@placewise.edu", "private@placewise.edu", "9876543210"]:
        assert pii not in on_txt
