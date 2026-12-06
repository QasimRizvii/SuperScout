"""
SuperScout Backend — FastAPI Authentication & RBAC Dependencies
"""
from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import get_client_ip, safe_decode_access_token
from app.db.session import get_db
from app.models.auth import User, UserSession
from app.models.enums import UserRole
from app.services.auth.audit_service import AuditService
from app.services.auth.permissions import Permission, has_permission

_bearer_scheme = HTTPBearer(auto_error=False)


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt


def _extract_valid_user_and_sid(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials],
    db: Session,
) -> tuple[User, Optional[str]]:
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = safe_decode_access_token(credentials.credentials)
    if not claims:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(claims["sub"])
        token_version = int(claims["tv"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active or user.token_version != token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is inactive or revoked.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    session_uid: Optional[str] = claims.get("sid")
    if session_uid:
        sess = db.scalar(select(UserSession).where(UserSession.session_uid == session_uid))
        now = datetime.now(timezone.utc)
        if sess is None or sess.revoked_at is not None or _utc(sess.expires_at) <= now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session has expired or been revoked.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    request.state.current_user = user
    request.state.session_uid = session_uid
    return user, session_uid


def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Authenticate the current user from Bearer JWT and active session state."""
    user, _ = _extract_valid_user_and_sid(request, credentials, db)
    return user


def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_bearer_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """Best-effort user extraction (used e.g. on logout)."""
    if credentials is None:
        return None
    try:
        user, _ = _extract_valid_user_and_sid(request, credentials, db)
        return user
    except HTTPException:
        return None


def require_permission(permission: Permission):
    """Dependency enforcing centralized RBAC permission policy."""

    def _dependency(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        if not has_permission(user.role, permission):
            bind = db.get_bind()
            eng = getattr(bind, "engine", bind)
            is_mem_sqlite = (
                bind is not None
                and bind.dialect.name == "sqlite"
                and ":memory:" in str(getattr(eng, "url", ""))
            )
            if is_mem_sqlite:
                AuditService.record(
                    db,
                    action="rbac.access_denied",
                    outcome="denied",
                    actor_user=user,
                    target_type="Endpoint",
                    target_id=request.url.path,
                    status_code=403,
                    ip_address=get_client_ip(request),
                    details={"required_permission": permission.value, "method": request.method},
                )
                db.flush()
            else:
                with Session(bind=eng) as audit_sess:
                    AuditService.record(
                        audit_sess,
                        action="rbac.access_denied",
                        outcome="denied",
                        actor_user=user,
                        target_type="Endpoint",
                        target_id=request.url.path,
                        status_code=403,
                        ip_address=get_client_ip(request),
                        details={"required_permission": permission.value, "method": request.method},
                        commit=True,
                    )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions ({permission.value} required).",
            )
        return user

    return _dependency


def require_roles(*allowed_roles: UserRole):
    """Dependency restricting access to explicit UserRole values."""
    allowed_set = set(allowed_roles)

    def _dependency(
        request: Request,
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        try:
            user_role = user.role if isinstance(user.role, UserRole) else UserRole(str(user.role))
        except ValueError:
            user_role = None
        if user_role not in allowed_set:
            bind = db.get_bind()
            eng = getattr(bind, "engine", bind)
            is_mem_sqlite = (
                bind is not None
                and bind.dialect.name == "sqlite"
                and ":memory:" in str(getattr(eng, "url", ""))
            )
            if is_mem_sqlite:
                AuditService.record(
                    db,
                    action="rbac.role_denied",
                    outcome="denied",
                    actor_user=user,
                    target_type="Endpoint",
                    target_id=request.url.path,
                    status_code=403,
                    ip_address=get_client_ip(request),
                    details={
                        "allowed_roles": [r.value for r in allowed_roles],
                        "method": request.method,
                    },
                )
                db.flush()
            else:
                with Session(bind=eng) as audit_sess:
                    AuditService.record(
                        audit_sess,
                        action="rbac.role_denied",
                        outcome="denied",
                        actor_user=user,
                        target_type="Endpoint",
                        target_id=request.url.path,
                        status_code=403,
                        ip_address=get_client_ip(request),
                        details={
                            "allowed_roles": [r.value for r in allowed_roles],
                            "method": request.method,
                        },
                        commit=True,
                    )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to perform this action.",
            )
        return user

    return _dependency
