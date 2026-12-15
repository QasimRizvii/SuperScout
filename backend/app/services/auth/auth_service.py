"""
SuperScout Backend — Authentication & Session Management Service
"""
from datetime import datetime, timedelta, timezone
import hmac
from typing import Optional, Tuple
from fastapi import HTTPException, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    dummy_verify_password,
    generate_opaque_token,
    hash_password,
    hash_token_sha256,
    needs_password_rehash,
    normalize_email,
    verify_password,
)
from app.models.auth import User, UserSession
from app.models.enums import UserRole
from app.schemas.auth import (
    AuthTokenResponse,
    BootstrapAdminRequest,
    BootstrapStatusResponse,
    RegisterRequest,
    UserResponse,
)
from app.services.auth.audit_service import AuditService
from app.services.auth.permissions import ROLE_PERMISSIONS


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def build_user_response(user: User) -> UserResponse:
    role_enum = user.role if isinstance(user.role, UserRole) else UserRole(str(user.role))
    perms = sorted(p.value for p in ROLE_PERMISSIONS.get(role_enum, frozenset()))
    return UserResponse(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=role_enum,
        is_active=user.is_active,
        is_verified=user.is_verified,
        last_login_at=user.last_login_at,
        created_at=user.created_at,
        updated_at=user.updated_at,
        permissions=perms,
    )


class AuthService:
    @staticmethod
    def get_bootstrap_status(db: Session) -> BootstrapStatusResponse:
        settings = get_settings()
        admin_count = int(
            db.scalar(
                select(func.count(User.id)).where(User.role == UserRole.ADMIN)
            )
            or 0
        )
        secret_ready = bool(settings.ADMIN_BOOTSTRAP_SECRET and len(settings.ADMIN_BOOTSTRAP_SECRET.strip()) >= 8)
        return BootstrapStatusResponse(
            needs_initial_admin=(admin_count == 0),
            bootstrap_secret_configured=secret_ready,
            public_registration_enabled=bool(settings.ALLOW_PUBLIC_REGISTRATION),
        )

    @staticmethod
    def bootstrap_initial_admin(
        db: Session,
        req: BootstrapAdminRequest,
        *,
        ip_address: Optional[str] = None,
    ) -> UserResponse:
        settings = get_settings()
        expected_secret = (settings.ADMIN_BOOTSTRAP_SECRET or "").strip()
        if not expected_secret or len(expected_secret) < 8:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Initial Administrator web setup is disabled. Configure ADMIN_BOOTSTRAP_SECRET or use the server CLI.",
            )

        admin_count = int(
            db.scalar(
                select(func.count(User.id)).where(User.role == UserRole.ADMIN)
            )
            or 0
        )
        if admin_count > 0:
            AuditService.record(
                db,
                action="auth.bootstrap_admin",
                outcome="denied",
                actor_email=req.email,
                status_code=403,
                ip_address=ip_address,
                details={"reason": "admin_already_exists"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Initial Administrator is already configured. Sign in as an Administrator instead.",
            )

        if not hmac.compare_digest(req.bootstrap_secret.strip(), expected_secret):
            AuditService.record(
                db,
                action="auth.bootstrap_admin",
                outcome="failure",
                actor_email=req.email,
                status_code=403,
                ip_address=ip_address,
                details={"reason": "invalid_bootstrap_secret"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid setup key.",
            )

        if req.password != req.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password and confirmation password do not match.",
            )

        email = normalize_email(req.email)
        if db.scalar(select(User).where(User.email == email)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        admin = User(
            full_name=req.full_name,
            email=email,
            password_hash=hash_password(req.password),
            role=UserRole.ADMIN,
            is_active=True,
            is_verified=True,
            token_version=1,
        )
        db.add(admin)
        db.flush()

        AuditService.record(
            db,
            action="auth.bootstrap_admin",
            outcome="success",
            actor_user=admin,
            target_type="User",
            target_id=admin.id,
            status_code=201,
            ip_address=ip_address,
            details={"assigned_role": UserRole.ADMIN.value},
        )
        db.commit()
        db.refresh(admin)
        return build_user_response(admin)

    @staticmethod
    def register_user(
        db: Session,
        req: RegisterRequest,
        *,
        ip_address: Optional[str] = None,
    ) -> UserResponse:
        if req.password != req.confirm_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Password and confirmation password do not match.",
            )

        email = normalize_email(req.email)
        existing = db.scalar(select(User).where(User.email == email))
        if existing:
            AuditService.record(
                db,
                action="auth.register",
                outcome="failure",
                actor_email=email,
                status_code=409,
                ip_address=ip_address,
                details={"reason": "duplicate_email"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists.",
            )

        # Public registration strictly assigns least-privileged Read-only role
        user = User(
            full_name=req.full_name,
            email=email,
            password_hash=hash_password(req.password),
            role=UserRole.READ_ONLY,
            is_active=True,
            is_verified=False,
            token_version=1,
        )
        db.add(user)
        db.flush()

        AuditService.record(
            db,
            action="auth.register",
            outcome="success",
            actor_user=user,
            target_type="User",
            target_id=user.id,
            status_code=201,
            ip_address=ip_address,
            details={"assigned_role": UserRole.READ_ONLY.value},
        )
        db.commit()
        db.refresh(user)
        return build_user_response(user)

    @staticmethod
    def login_user(
        db: Session,
        *,
        email: str,
        password: str,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[AuthTokenResponse, str, str]:
        """
        Authenticate credentials cleanly without revealing account existence.
        Returns (AuthTokenResponse, raw_refresh_token, raw_csrf_token).
        """
        settings = get_settings()
        norm_email = normalize_email(email)
        now = datetime.now(timezone.utc)

        user = db.scalar(select(User).where(User.email == norm_email))
        if user is None:
            dummy_verify_password(password)
            AuditService.record(
                db,
                action="auth.login",
                outcome="failure",
                actor_email=norm_email,
                status_code=401,
                ip_address=ip_address,
                details={"reason": "invalid_credentials"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if user.locked_until is not None and _utc(user.locked_until) > now:
            dummy_verify_password(password)
            AuditService.record(
                db,
                action="auth.login",
                outcome="denied",
                actor_user=user,
                status_code=401,
                ip_address=ip_address,
                details={"reason": "account_locked"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not user.is_active:
            dummy_verify_password(password)
            AuditService.record(
                db,
                action="auth.login",
                outcome="denied",
                actor_user=user,
                status_code=401,
                ip_address=ip_address,
                details={"reason": "inactive_account"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        if not verify_password(password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= settings.LOGIN_MAX_FAILED_ATTEMPTS:
                user.locked_until = now + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
            AuditService.record(
                db,
                action="auth.login",
                outcome="failure",
                actor_user=user,
                status_code=401,
                ip_address=ip_address,
                details={
                    "reason": "bad_password",
                    "failed_attempts": user.failed_login_attempts,
                },
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password.",
            )

        # Credentials valid — upgrade hash if Argon2 parameters changed
        if needs_password_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = now

        raw_refresh = generate_opaque_token(32)
        raw_csrf = generate_opaque_token(24)
        session_uid = generate_opaque_token(18)

        session_row = UserSession(
            session_uid=session_uid,
            user_id=user.id,
            refresh_token_hash=hash_token_sha256(raw_refresh),
            csrf_token_hash=hash_token_sha256(raw_csrf),
            ip_address=ip_address,
            user_agent=(user_agent or "")[:255] or None,
            expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            last_used_at=now,
        )
        db.add(session_row)

        role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
        access_token = create_access_token(
            user_id=user.id,
            role=role_val,
            token_version=user.token_version,
            session_uid=session_uid,
        )

        AuditService.record(
            db,
            action="auth.login",
            outcome="success",
            actor_user=user,
            target_type="UserSession",
            target_id=session_uid,
            status_code=200,
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(user)

        payload = AuthTokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            csrf_token=raw_csrf,
            user=build_user_response(user),
        )
        return payload, raw_refresh, raw_csrf

    @staticmethod
    def validate_csrf_double_submit(
        cookie_csrf: Optional[str],
        header_csrf: Optional[str],
        expected_hash: Optional[str] = None,
    ) -> None:
        """Enforce CSRF double-submit verification on cookie-authenticated endpoints."""
        if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF validation failed.",
            )
        if expected_hash and not hmac.compare_digest(hash_token_sha256(header_csrf), expected_hash):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="CSRF token mismatch.",
            )

    @staticmethod
    def refresh_session(
        db: Session,
        *,
        raw_refresh_token: Optional[str],
        cookie_csrf: Optional[str],
        header_csrf: Optional[str],
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
    ) -> Tuple[AuthTokenResponse, str, str]:
        if not raw_refresh_token:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing refresh session.",
            )

        settings = get_settings()
        now = datetime.now(timezone.utc)
        token_hash = hash_token_sha256(raw_refresh_token)
        sess = db.scalar(select(UserSession).where(UserSession.refresh_token_hash == token_hash))
        if sess is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid or expired session.",
            )

        # Replay detection: if a rotated/revoked refresh token is reused, revoke entire user session family
        if sess.revoked_at is not None:
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == sess.user_id, UserSession.revoked_at.is_(None))
                .values(revoked_at=now, revoked_reason="refresh_reuse_detected")
            )
            AuditService.record(
                db,
                action="auth.refresh.reuse_detected",
                outcome="denied",
                target_type="User",
                target_id=sess.user_id,
                status_code=401,
                ip_address=ip_address,
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has been revoked.",
            )

        AuthService.validate_csrf_double_submit(cookie_csrf, header_csrf, expected_hash=sess.csrf_token_hash)

        if _utc(sess.expires_at) <= now:
            sess.revoked_at = now
            sess.revoked_reason = "expired"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expired.",
            )

        user = db.scalar(select(User).where(User.id == sess.user_id))
        if user is None or not user.is_active:
            sess.revoked_at = now
            sess.revoked_reason = "user_inactive"
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is inactive.",
            )

        # Rotate refresh & CSRF tokens atomically
        sess.revoked_at = now
        sess.revoked_reason = "rotated"
        sess.last_used_at = now

        new_refresh = generate_opaque_token(32)
        new_csrf = generate_opaque_token(24)
        new_sid = generate_opaque_token(18)

        new_sess = UserSession(
            session_uid=new_sid,
            user_id=user.id,
            refresh_token_hash=hash_token_sha256(new_refresh),
            csrf_token_hash=hash_token_sha256(new_csrf),
            ip_address=ip_address,
            user_agent=(user_agent or "")[:255] or None,
            expires_at=now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            last_used_at=now,
        )
        db.add(new_sess)

        role_val = user.role.value if hasattr(user.role, "value") else str(user.role)
        access_token = create_access_token(
            user_id=user.id,
            role=role_val,
            token_version=user.token_version,
            session_uid=new_sid,
        )

        AuditService.record(
            db,
            action="auth.refresh",
            outcome="success",
            actor_user=user,
            target_type="UserSession",
            target_id=new_sid,
            status_code=200,
            ip_address=ip_address,
        )
        db.commit()

        payload = AuthTokenResponse(
            access_token=access_token,
            token_type="bearer",
            expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            csrf_token=new_csrf,
            user=build_user_response(user),
        )
        return payload, new_refresh, new_csrf

    @staticmethod
    def logout_session(
        db: Session,
        *,
        raw_refresh_token: Optional[str],
        cookie_csrf: Optional[str],
        header_csrf: Optional[str],
        actor_user: Optional[User] = None,
        session_uid: Optional[str] = None,
        ip_address: Optional[str] = None,
    ) -> None:
        now = datetime.now(timezone.utc)
        target_sess: Optional[UserSession] = None

        if raw_refresh_token:
            target_sess = db.scalar(
                select(UserSession).where(
                    UserSession.refresh_token_hash == hash_token_sha256(raw_refresh_token)
                )
            )
            if target_sess and target_sess.revoked_at is None:
                AuthService.validate_csrf_double_submit(
                    cookie_csrf, header_csrf, expected_hash=target_sess.csrf_token_hash
                )
                target_sess.revoked_at = now
                target_sess.revoked_reason = "user_logout"

        if session_uid:
            by_sid = db.scalar(select(UserSession).where(UserSession.session_uid == session_uid))
            if by_sid and by_sid.revoked_at is None:
                by_sid.revoked_at = now
                by_sid.revoked_reason = "user_logout"
                target_sess = target_sess or by_sid

        AuditService.record(
            db,
            action="auth.logout",
            outcome="success",
            actor_user=actor_user,
            target_type="UserSession",
            target_id=target_sess.session_uid if target_sess else session_uid,
            status_code=200,
            ip_address=ip_address,
        )
        db.commit()

    @staticmethod
    def change_password(
        db: Session,
        *,
        user: User,
        current_password: str,
        new_password: str,
        confirm_new_password: str,
        ip_address: Optional[str] = None,
    ) -> None:
        if new_password != confirm_new_password:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password and confirmation do not match.",
            )
        if not verify_password(current_password, user.password_hash):
            AuditService.record(
                db,
                action="auth.password_change",
                outcome="failure",
                actor_user=user,
                status_code=400,
                ip_address=ip_address,
                details={"reason": "incorrect_current_password"},
                commit=True,
            )
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Current password is incorrect.",
            )
        if verify_password(new_password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="New password must differ from current password.",
            )

        now = datetime.now(timezone.utc)
        user.password_hash = hash_password(new_password)
        user.token_version += 1

        # Revoke all active refresh/access sessions cleanly
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="password_changed")
        )

        AuditService.record(
            db,
            action="auth.password_change",
            outcome="success",
            actor_user=user,
            target_type="User",
            target_id=user.id,
            status_code=200,
            ip_address=ip_address,
            details={"sessions_revoked": True},
        )
        db.commit()

