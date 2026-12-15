"""
SuperScout Backend — Phase 2 Authentication, RBAC, Rate-Limiting & Security Tests
"""
from datetime import datetime, timedelta, timezone
import json
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.db.base import Base
from app.db.session import SessionLocal, get_db
from app.main import create_app
from app.models.auth import AuditLog, RateLimitBucket, User, UserSession
from app.models.enums import PlayerRole, UserRole
from app.models.player import Player
from app.models.team import Team
from app.services.auth.audit_service import sanitize_audit_details


@pytest.fixture()
def sec_db():
    """Isolated per-test SQLite DB so commit()/rollback() tests never leak across suite."""
    eng = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    LocalSession = sessionmaker(autocommit=False, autoflush=False, bind=eng)
    db = LocalSession()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=eng)
        eng.dispose()


@pytest.fixture()
def sec_app(sec_db: Session):
    app = create_app()

    def _override_get_db():
        try:
            yield sec_db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    return app


@pytest.fixture()
def anon(sec_app):
    with TestClient(sec_app, raise_server_exceptions=False) as tc:
        yield tc


def _seed_user(db: Session, email: str, role: UserRole, password: str = "StrongPass!2026", is_active: bool = True) -> User:
    u = User(
        full_name=f"User {role.value}",
        email=email.lower(),
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
        is_verified=True,
        token_version=1,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _login_and_get_headers(client: TestClient, email: str, password: str = "StrongPass!2026") -> dict:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return {
        "Authorization": f"Bearer {data['access_token']}",
        "X-CSRF-Token": data["csrf_token"],
    }


def test_password_hashing_argon2id():
    pw = "CricketScout#2026"
    h1 = hash_password(pw)
    h2 = hash_password(pw)
    assert h1.startswith("$argon2id$")
    assert h1 != h2  # unique random salt per hash
    assert verify_password(pw, h1) is True
    assert verify_password("WrongPass!123", h1) is False


def test_registration_validation_and_role_escalation_blocked(
    anon: TestClient, sec_db: Session, monkeypatch
):
    # Explicitly enable public registration for validation & escalation checks
    monkeypatch.setattr(get_settings(), "ALLOW_PUBLIC_REGISTRATION", True)

    # Invalid email
    r_bad_email = anon.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Bad Email",
            "email": "not-an-email",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert r_bad_email.status_code == 422

    # Weak password
    r_weak_pw = anon.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Weak Pw",
            "email": "weak@superscout.test",
            "password": "short",
            "confirm_password": "short",
        },
    )
    assert r_weak_pw.status_code == 422

    # Role injection rejected cleanly (extra="forbid")
    r_escalate = anon.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Attacker",
            "email": "attacker@superscout.test",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
            "role": "admin",
        },
    )
    assert r_escalate.status_code == 422

    # Valid registration normalizes email and assigns READ_ONLY
    r_ok = anon.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Priya Sharma",
            "email": "  Priya.Sharma@Franchise.COM ",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert r_ok.status_code == 201
    body = r_ok.json()
    assert body["email"] == "priya.sharma@franchise.com"
    assert body["role"] == "read_only"
    assert body["is_verified"] is False
    assert "password_hash" not in body

    # Duplicate email collision (case-insensitive)
    r_dup = anon.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Duplicate",
            "email": "priya.sharma@franchise.com",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert r_dup.status_code == 409


def test_initial_admin_bootstrap_and_admin_user_provisioning(
    anon: TestClient, sec_db: Session, monkeypatch
):
    # Public self-registration is disabled by default (admin-only provisioning)
    r_disabled = anon.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Public User",
            "email": "public@superscout.test",
            "password": "StrongPassword!1",
            "confirm_password": "StrongPassword!1",
        },
    )
    assert r_disabled.status_code == 403

    # Status shows initial admin needed and public registration disabled
    st1 = anon.get("/api/v1/auth/bootstrap-status")
    assert st1.status_code == 200
    assert st1.json()["needs_initial_admin"] is True
    assert st1.json()["public_registration_enabled"] is False

    # Unconfigured ADMIN_BOOTSTRAP_SECRET blocks web bootstrap (403)
    monkeypatch.setattr(get_settings(), "ADMIN_BOOTSTRAP_SECRET", "")
    r_no_sec = anon.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "bootstrap_secret": "anything123",
            "full_name": "First Admin",
            "email": "first.admin@superscout.test",
            "password": "StrongAdmin!2026",
            "confirm_password": "StrongAdmin!2026",
        },
    )
    assert r_no_sec.status_code == 403

    # Configure setup secret and test wrong vs valid secret
    monkeypatch.setattr(get_settings(), "ADMIN_BOOTSTRAP_SECRET", "OneTimeSetupSecret!2026")
    st2 = anon.get("/api/v1/auth/bootstrap-status")
    assert st2.json()["bootstrap_secret_configured"] is True

    r_bad_sec = anon.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "bootstrap_secret": "wrong-secret",
            "full_name": "First Admin",
            "email": "first.admin@superscout.test",
            "password": "StrongAdmin!2026",
            "confirm_password": "StrongAdmin!2026",
        },
    )
    assert r_bad_sec.status_code == 403

    r_boot = anon.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "bootstrap_secret": "OneTimeSetupSecret!2026",
            "full_name": "First Admin",
            "email": "first.admin@superscout.test",
            "password": "StrongAdmin!2026",
            "confirm_password": "StrongAdmin!2026",
        },
    )
    assert r_boot.status_code == 201
    assert r_boot.json()["role"] == "admin"

    # Second bootstrap attempt permanently blocked once an admin exists
    assert anon.get("/api/v1/auth/bootstrap-status").json()["needs_initial_admin"] is False
    r_boot_twice = anon.post(
        "/api/v1/auth/bootstrap-admin",
        json={
            "bootstrap_secret": "OneTimeSetupSecret!2026",
            "full_name": "Second Admin",
            "email": "second.admin@superscout.test",
            "password": "StrongAdmin!2026",
            "confirm_password": "StrongAdmin!2026",
        },
    )
    assert r_boot_twice.status_code == 403

    # Sign in as created Admin and provision a Scout via POST /admin/users
    admin_hdrs = _login_and_get_headers(anon, "first.admin@superscout.test", "StrongAdmin!2026")
    r_prov = anon.post(
        "/api/v1/admin/users",
        headers=admin_hdrs,
        json={
            "full_name": "Lead Scout",
            "email": "lead.scout@superscout.test",
            "password": "ScoutPassword!2026",
            "confirm_password": "ScoutPassword!2026",
            "role": "scout",
            "is_active": True,
        },
    )
    assert r_prov.status_code == 201
    assert r_prov.json()["role"] == "scout"

    # Scout cannot create users via POST /admin/users (403)
    scout_hdrs = _login_and_get_headers(anon, "lead.scout@superscout.test", "ScoutPassword!2026")
    assert (
        anon.post(
            "/api/v1/admin/users",
            headers=scout_hdrs,
            json={
                "full_name": "Unauthorized",
                "email": "unauth.created@superscout.test",
                "password": "ScoutPassword!2026",
                "confirm_password": "ScoutPassword!2026",
                "role": "read_only",
            },
        ).status_code
        == 403
    )


def test_login_lockout_inactive_and_session_lifecycle(anon: TestClient, sec_app, sec_db: Session):
    _seed_user(sec_db, "active@superscout.test", UserRole.SCOUT)
    _seed_user(sec_db, "inactive@superscout.test", UserRole.SCOUT, is_active=False)

    # Inactive account cannot log in (returns generic 401 without revealing state)
    r_inact = anon.post(
        "/api/v1/auth/login",
        json={"email": "inactive@superscout.test", "password": "StrongPass!2026"},
    )
    assert r_inact.status_code == 401
    assert "inactive" not in r_inact.text.lower()

    # Wrong password rejected generically
    r_bad = anon.post(
        "/api/v1/auth/login",
        json={"email": "active@superscout.test", "password": "WrongPassword!99"},
    )
    assert r_bad.status_code == 401
    assert r_bad.json()["detail"] == "Invalid email or password."

    # Successful login sets HttpOnly refresh cookie + csrf token + returns Bearer JWT
    r_ok = anon.post(
        "/api/v1/auth/login",
        json={"email": "active@superscout.test", "password": "StrongPass!2026"},
    )
    assert r_ok.status_code == 200
    tok = r_ok.json()["access_token"]
    csrf = r_ok.json()["csrf_token"]
    assert "superscout_refresh" in anon.cookies

    # /me succeeds with Bearer JWT and includes no-store cache control + security headers
    me_resp = anon.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"})
    assert me_resp.status_code == 200
    assert me_resp.headers.get("cache-control") == "no-store"
    assert me_resp.headers.get("x-content-type-options") == "nosniff"
    assert me_resp.headers.get("x-frame-options") == "DENY"

    # Refresh WITHOUT X-CSRF-Token fails with 403 CSRF validation failed
    r_csrf_fail = anon.post("/api/v1/auth/refresh")
    assert r_csrf_fail.status_code == 403

    # Capture old refresh cookie before rotating
    old_refresh_cookie = anon.cookies.get("superscout_refresh")

    # Refresh WITH valid X-CSRF-Token rotates refresh token
    r_ref = anon.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
    assert r_ref.status_code == 200
    new_tok = r_ref.json()["access_token"]
    new_csrf = r_ref.json()["csrf_token"]
    assert anon.cookies.get("superscout_refresh") != old_refresh_cookie

    # Replay detection: reusing rotated old refresh cookie revokes entire session family
    with TestClient(sec_app, raise_server_exceptions=False) as replay_client:
        replay_client.cookies.set("superscout_refresh", old_refresh_cookie)
        replay_client.cookies.set("superscout_csrf", csrf)
        r_replay = replay_client.post("/api/v1/auth/refresh", headers={"X-CSRF-Token": csrf})
        assert r_replay.status_code == 401

    # Because replay revoked the family, the newly rotated token must ALSO be rejected now
    r_after_replay = anon.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_tok}"})
    assert r_after_replay.status_code == 401

    # Fresh login -> logout invalidates active session immediately
    hdrs = _login_and_get_headers(anon, "active@superscout.test")
    r_logout = anon.post("/api/v1/auth/logout", headers=hdrs)
    assert r_logout.status_code == 200
    assert anon.get("/api/v1/auth/me", headers=hdrs).status_code == 401


def test_password_change_revokes_all_sessions(sec_app, sec_db: Session):
    _seed_user(sec_db, "pwuser@superscout.test", UserRole.ANALYST)
    with TestClient(sec_app, raise_server_exceptions=False) as c1, TestClient(
        sec_app, raise_server_exceptions=False
    ) as c2:
        h1 = _login_and_get_headers(c1, "pwuser@superscout.test")
        h2 = _login_and_get_headers(c2, "pwuser@superscout.test")

        assert c2.get("/api/v1/auth/me", headers=h2).status_code == 200

        r_chg = c1.post(
            "/api/v1/auth/change-password",
            headers=h1,
            json={
                "current_password": "StrongPass!2026",
                "new_password": "UpdatedStrong!2027",
                "confirm_new_password": "UpdatedStrong!2027",
            },
        )
        assert r_chg.status_code == 200

        # Both sessions must now be invalidated immediately
        assert c1.get("/api/v1/auth/me", headers=h1).status_code == 401
        assert c2.get("/api/v1/auth/me", headers=h2).status_code == 401

        # Old password rejected, new password succeeds
        assert (
            c1.post(
                "/api/v1/auth/login",
                json={"email": "pwuser@superscout.test", "password": "StrongPass!2026"},
            ).status_code
            == 401
        )
        assert (
            c1.post(
                "/api/v1/auth/login",
                json={"email": "pwuser@superscout.test", "password": "UpdatedStrong!2027"},
            ).status_code
            == 200
        )


def test_expired_and_malformed_tokens_rejected(anon: TestClient, sec_db: Session):
    u = _seed_user(sec_db, "toktest@superscout.test", UserRole.ANALYST)

    assert anon.get("/api/v1/players").status_code == 401
    assert (
        anon.get("/api/v1/players", headers={"Authorization": "Bearer not.a.jwt"}).status_code
        == 401
    )

    expired_jwt = create_access_token(
        user_id=u.id,
        role=UserRole.ANALYST.value,
        token_version=u.token_version,
        expires_delta=timedelta(minutes=-5),
    )
    assert (
        anon.get("/api/v1/players", headers={"Authorization": f"Bearer {expired_jwt}"}).status_code
        == 401
    )


def test_rbac_matrix_across_all_four_roles(sec_app, sec_db: Session):
    p = Player(name="Jasprit Bumrah", role=PlayerRole.BOWLER)
    t = Team(name="Mumbai Indians", abbreviation="MI", team_type="franchise", country="India")
    sec_db.add_all([p, t])
    sec_db.commit()
    sec_db.refresh(p)

    _seed_user(sec_db, "admin@superscout.test", UserRole.ADMIN)
    _seed_user(sec_db, "scout1@superscout.test", UserRole.SCOUT)
    _seed_user(sec_db, "scout2@superscout.test", UserRole.SCOUT)
    _seed_user(sec_db, "analyst@superscout.test", UserRole.ANALYST)
    _seed_user(sec_db, "viewer@superscout.test", UserRole.READ_ONLY)

    with TestClient(sec_app, raise_server_exceptions=False) as c:
        h_admin = _login_and_get_headers(c, "admin@superscout.test")
        h_scout1 = _login_and_get_headers(c, "scout1@superscout.test")
        h_scout2 = _login_and_get_headers(c, "scout2@superscout.test")
        h_analyst = _login_and_get_headers(c, "analyst@superscout.test")
        h_viewer = _login_and_get_headers(c, "viewer@superscout.test")

        # 1. Public health check always open
        assert c.get("/api/v1/health").status_code in (200, 503)

        # 2. All roles can read historical players directory
        for hdr in (h_admin, h_scout1, h_analyst, h_viewer):
            assert c.get("/api/v1/players", headers=hdr).status_code == 200

        # 3. Read-only blocked from scouting, scenarios, data centre, and admin
        assert c.get("/api/v1/scouting/discover", headers=h_viewer).status_code == 403
        assert (
            c.post(
                "/api/v1/scouting/watchlist",
                headers=h_viewer,
                json={"player_id": p.id, "priority": "HIGH"},
            ).status_code
            == 403
        )
        assert (
            c.post(
                "/api/v1/match-intelligence/context",
                headers=h_viewer,
                json={"match_type": "T20", "overs_bowled": 5.0},
            ).status_code
            == 403
        )
        assert c.get("/api/v1/data-centre/overview", headers=h_viewer).status_code == 403
        assert c.get("/api/v1/admin/users", headers=h_viewer).status_code == 403

        # 4. Analyst can read Data Centre & Data Quality, run scenarios, read scouting, but CANNOT write scouting or trigger imports
        assert c.get("/api/v1/data-centre/overview", headers=h_analyst).status_code == 200
        assert c.get("/api/v1/data-quality/report", headers=h_analyst).status_code == 200
        assert c.get("/api/v1/scouting/discover", headers=h_analyst).status_code == 200
        assert (
            c.post(
                "/api/v1/scouting/watchlist",
                headers=h_analyst,
                json={"player_id": p.id, "priority": "HIGH"},
            ).status_code
            == 403
        )
        assert (
            c.post(
                "/api/v1/data-centre/imports/cricsheet",
                headers=h_analyst,
                json={"confirm_admin_action": True, "dry_run": True},
            ).status_code
            == 403
        )
        assert c.get("/api/v1/admin/audit-logs", headers=h_analyst).status_code == 403

        # 5. Scout can manage personal watchlist & notes, but CANNOT read Data Centre, trigger imports, or access admin
        wl_create = c.post(
            "/api/v1/scouting/watchlist",
            headers=h_scout1,
            json={"player_id": p.id, "priority": "HIGH", "notes": "Target pacer"},
        )
        assert wl_create.status_code == 201
        wl_id = wl_create.json()["id"]

        # Another scout cannot modify or delete scout1's personal watchlist item
        assert (
            c.patch(
                f"/api/v1/scouting/watchlist/{wl_id}",
                headers=h_scout2,
                json={"priority": "LOW"},
            ).status_code
            == 403
        )
        assert c.delete(f"/api/v1/scouting/watchlist/{wl_id}", headers=h_scout2).status_code == 403
        # Owner scout1 succeeds
        assert c.delete(f"/api/v1/scouting/watchlist/{wl_id}", headers=h_scout1).status_code == 204

        assert c.get("/api/v1/data-centre/overview", headers=h_scout1).status_code == 403
        assert (
            c.post(
                "/api/v1/data-centre/imports/cricsheet",
                headers=h_scout1,
                json={"confirm_admin_action": True, "dry_run": True},
            ).status_code
            == 403
        )
        assert c.get("/api/v1/admin/users", headers=h_scout1).status_code == 403

        # 6. Admin can manage users/roles/status, view audit logs, and pass RBAC on Cricsheet import
        users_resp = c.get("/api/v1/admin/users", headers=h_admin)
        assert users_resp.status_code == 200
        assert users_resp.json()["total"] == 5

        admin_row = next(u for u in users_resp.json()["items"] if u["email"] == "admin@superscout.test")
        viewer_row = next(u for u in users_resp.json()["items"] if u["email"] == "viewer@superscout.test")

        # Cannot change own role or demote last active admin or deactivate self
        assert (
            c.patch(
                f"/api/v1/admin/users/{admin_row['id']}/role",
                headers=h_admin,
                json={"role": "analyst"},
            ).status_code
            == 400
        )
        assert (
            c.patch(
                f"/api/v1/admin/users/{admin_row['id']}/status",
                headers=h_admin,
                json={"is_active": False},
            ).status_code
            == 400
        )

        # Admin upgrades viewer -> scout, then deactivates -> existing viewer token invalidated immediately
        r_prom = c.patch(
            f"/api/v1/admin/users/{viewer_row['id']}/role",
            headers=h_admin,
            json={"role": "scout"},
        )
        assert r_prom.status_code == 200
        assert r_prom.json()["role"] == "scout"
        # Old token_version invalidated immediately
        assert c.get("/api/v1/players", headers=h_viewer).status_code == 401

        r_deact = c.patch(
            f"/api/v1/admin/users/{viewer_row['id']}/status",
            headers=h_admin,
            json={"is_active": False},
        )
        assert r_deact.status_code == 200
        assert r_deact.json()["is_active"] is False

        # Audit logs accessible only to Admin and contain zero leaked passwords
        aud_resp = c.get("/api/v1/admin/audit-logs", headers=h_admin)
        assert aud_resp.status_code == 200
        assert aud_resp.json()["total"] >= 4
        raw_aud = aud_resp.text
        assert "StrongPass!2026" not in raw_aud
        assert "$argon2id$" not in raw_aud


def test_rate_limiting_and_cors_and_audit_sanitization(anon: TestClient, sec_db: Session):
    # Rate limit login after 5 requests within 60s window
    for i in range(5):
        resp = anon.post(
            "/api/v1/auth/login",
            json={"email": "nobody@superscout.test", "password": "BadPassword!1"},
        )
        assert resp.status_code == 401

    resp_429 = anon.post(
        "/api/v1/auth/login",
        json={"email": "nobody@superscout.test", "password": "BadPassword!1"},
    )
    assert resp_429.status_code == 429
    assert "retry-after" in {k.lower() for k in resp_429.headers.keys()}

    # CORS check: allowed origin vs untrusted origin
    ok_cors = anon.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "http://localhost:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert ok_cors.headers.get("access-control-allow-origin") == "http://localhost:3000"

    bad_cors = anon.options(
        "/api/v1/auth/login",
        headers={
            "Origin": "https://evil-attacker.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert bad_cors.headers.get("access-control-allow-origin") is None

    # Sanitizer check
    cleaned = sanitize_audit_details(
        {"password": "abc", "nested": {"refresh_token": "xyz", "safe": 123}}
    )
    assert cleaned == {
        "password": "[REDACTED]",
        "nested": {"refresh_token": "[REDACTED]", "safe": 123},
    }


def _postgres_available() -> bool:
    try:
        with SessionLocal() as db:
            db.execute(select(1))
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _postgres_available(), reason="Local PostgreSQL not reachable in sandbox")
def test_postgresql_auth_rbac_audit_integration():
    """
    Real PostgreSQL integration check exercising Users, UserSessions, RateLimitBuckets,
    AuditLogs, and RBAC against the live migrated database, cleaning up test records cleanly.
    """
    test_email = "pg_sec_integration@superscout.local"
    app = create_app()
    with SessionLocal() as db:
        existing = db.scalar(select(User).where(User.email == test_email))
        if existing:
            db.delete(existing)
            db.commit()

        user = User(
            full_name="PG Integration Admin",
            email=test_email,
            password_hash=hash_password("PgIntegration!2026"),
            role=UserRole.ADMIN,
            is_active=True,
            is_verified=True,
            token_version=1,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        uid = user.id

    try:
        with TestClient(app, raise_server_exceptions=False) as pg_client:
            # Unauth blocked
            assert pg_client.get("/api/v1/data-centre/overview").status_code == 401

            # Login against live Postgres
            login_resp = pg_client.post(
                "/api/v1/auth/login",
                json={"email": test_email, "password": "PgIntegration!2026"},
            )
            assert login_resp.status_code == 200
            data = login_resp.json()
            hdrs = {"Authorization": f"Bearer {data['access_token']}", "X-CSRF-Token": data["csrf_token"]}

            # Live Postgres historical & Data Centre read + audit logs read
            assert pg_client.get("/api/v1/data-centre/overview", headers=hdrs).status_code == 200
            assert pg_client.get("/api/v1/admin/audit-logs", headers=hdrs).status_code == 200

            # Logout persists revocation to Postgres
            assert pg_client.post("/api/v1/auth/logout", headers=hdrs).status_code == 200
            assert pg_client.get("/api/v1/auth/me", headers=hdrs).status_code == 401
    finally:
        with SessionLocal() as cleanup_db:
            cleanup_db.query(AuditLog).filter(AuditLog.actor_email == test_email).delete()
            cleanup_db.query(RateLimitBucket).filter(RateLimitBucket.key.like("auth_%")).delete()
            u = cleanup_db.scalar(select(User).where(User.email == test_email))
            if u:
                cleanup_db.delete(u)
            cleanup_db.commit()

