"""
SuperScout Backend — Administrator User Management & Audit Log Endpoints
"""
from datetime import datetime, timezone
import math
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import desc, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.security import get_client_ip, hash_password, normalize_email
from app.db.session import get_db
from app.models.auth import AuditLog, User, UserSession
from app.models.enums import UserRole
from app.schemas.auth import (
    AdminCreateUserRequest,
    AdminRoleUpdateRequest,
    AdminStatusUpdateRequest,
    AuditLogItem,
    UserResponse,
)
from app.schemas.common import PaginatedResponse
from app.services.auth.audit_service import AuditService
from app.services.auth.auth_service import build_user_response
from app.services.auth.dependencies import require_roles

router = APIRouter(prefix="/admin", tags=["Administration"])


def _count_other_active_admins(db: Session, exclude_user_id: int) -> int:
    return int(
        db.scalar(
            select(func.count(User.id)).where(
                User.id != exclude_user_id,
                User.role == UserRole.ADMIN,
                User.is_active.is_(True),
            )
        )
        or 0
    )


@router.get("/users", response_model=PaginatedResponse[UserResponse])
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    search: Optional[str] = Query(None),
    role: Optional[UserRole] = Query(None),
    is_active: Optional[bool] = Query(None),
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(User)
    if search:
        pat = f"%{search.strip()}%"
        stmt = stmt.where(or_(User.full_name.ilike(pat), User.email.ilike(pat)))
    if role is not None:
        stmt = stmt.where(User.role == role)
    if is_active is not None:
        stmt = stmt.where(User.is_active == is_active)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(desc(User.created_at), User.id.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedResponse[UserResponse](
        items=[build_user_response(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user_by_admin(
    payload: AdminCreateUserRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    """Create a new user account with any role (Administrator only)."""
    if payload.password != payload.confirm_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password and confirmation password do not match.",
        )

    email = normalize_email(payload.email)
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    new_user = User(
        full_name=payload.full_name,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        is_active=payload.is_active,
        is_verified=True,
        token_version=1,
    )
    db.add(new_user)
    db.flush()

    AuditService.record(
        db,
        action="admin.user.create",
        outcome="success",
        actor_user=admin_user,
        target_type="User",
        target_id=new_user.id,
        status_code=201,
        ip_address=get_client_ip(request),
        details={"email": new_user.email, "role": payload.role.value, "is_active": payload.is_active},
    )
    db.commit()
    db.refresh(new_user)
    return build_user_response(new_user)


@router.patch("/users/{user_id}/role", response_model=UserResponse)
def update_user_role(
    user_id: int,
    payload: AdminRoleUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    if user_id == admin_user.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot change their own role.",
        )

    target = db.scalar(select(User).where(User.id == user_id))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    old_role = target.role.value if hasattr(target.role, "value") else str(target.role)
    if old_role == UserRole.ADMIN.value and payload.role != UserRole.ADMIN:
        if _count_other_active_admins(db, target.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot demote the last active Administrator.",
            )

    target.role = payload.role
    target.token_version += 1

    AuditService.record(
        db,
        action="admin.user.role_change",
        outcome="success",
        actor_user=admin_user,
        target_type="User",
        target_id=target.id,
        status_code=200,
        ip_address=get_client_ip(request),
        details={"old_role": old_role, "new_role": payload.role.value},
    )
    db.commit()
    db.refresh(target)
    return build_user_response(target)


@router.patch("/users/{user_id}/status", response_model=UserResponse)
def update_user_status(
    user_id: int,
    payload: AdminStatusUpdateRequest,
    request: Request,
    admin_user: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    if user_id == admin_user.id and not payload.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own account.",
        )

    target = db.scalar(select(User).where(User.id == user_id))
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    role_val = target.role.value if hasattr(target.role, "value") else str(target.role)
    if role_val == UserRole.ADMIN.value and target.is_active and not payload.is_active:
        if _count_other_active_admins(db, target.id) == 0:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot deactivate the last active Administrator.",
            )

    old_status = target.is_active
    target.is_active = payload.is_active
    target.token_version += 1

    if not payload.is_active:
        now = datetime.now(timezone.utc)
        db.execute(
            update(UserSession)
            .where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="account_deactivated")
        )

    AuditService.record(
        db,
        action="admin.user.status_change",
        outcome="success",
        actor_user=admin_user,
        target_type="User",
        target_id=target.id,
        status_code=200,
        ip_address=get_client_ip(request),
        details={"old_is_active": old_status, "new_is_active": payload.is_active},
    )
    db.commit()
    db.refresh(target)
    return build_user_response(target)


@router.get("/audit-logs", response_model=PaginatedResponse[AuditLogItem])
def list_audit_logs(
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    action: Optional[str] = Query(None),
    outcome: Optional[str] = Query(None),
    actor_user_id: Optional[int] = Query(None),
    _: User = Depends(require_roles(UserRole.ADMIN)),
    db: Session = Depends(get_db),
):
    stmt = select(AuditLog)
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"%{action.strip()}%"))
    if outcome:
        stmt = stmt.where(AuditLog.outcome == outcome.strip().lower())
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(
        db.scalars(
            stmt.order_by(desc(AuditLog.created_at), desc(AuditLog.id))
            .offset((page - 1) * page_size)
            .limit(page_size)
        ).all()
    )
    return PaginatedResponse[AuditLogItem](
        items=[AuditLogItem.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )

