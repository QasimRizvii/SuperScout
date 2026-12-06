"""
SuperScout Backend — Security Audit Logging Service

Records security-sensitive events without ever storing passwords, password hashes,
tokens, cookies, or signing secrets.
"""
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session

from app.models.auth import AuditLog, User

_SENSITIVE_KEY_FRAGMENTS = (
    "password",
    "passwd",
    "secret",
    "token",
    "cookie",
    "authorization",
    "hash",
    "csrf",
)


def sanitize_audit_details(data: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Strip or redact sensitive keys recursively before saving audit metadata."""
    if data is None:
        return None
    sanitized: Dict[str, Any] = {}
    for k, v in data.items():
        low_k = str(k).lower()
        if any(frag in low_k for frag in _SENSITIVE_KEY_FRAGMENTS):
            sanitized[k] = "[REDACTED]"
        elif isinstance(v, dict):
            sanitized[k] = sanitize_audit_details(v)
        elif isinstance(v, list):
            sanitized[k] = [
                sanitize_audit_details(item) if isinstance(item, dict) else item for item in v
            ]
        else:
            sanitized[k] = v
    return sanitized


class AuditService:
    @staticmethod
    def record(
        db: Session,
        *,
        action: str,
        outcome: str = "success",
        actor_user: Optional[User] = None,
        actor_email: Optional[str] = None,
        actor_role: Optional[str] = None,
        target_type: Optional[str] = None,
        target_id: Optional[Any] = None,
        status_code: Optional[int] = None,
        ip_address: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
        commit: bool = False,
    ) -> AuditLog:
        role_val = actor_role
        if actor_user is not None and role_val is None:
            role_val = (
                actor_user.role.value
                if hasattr(actor_user.role, "value")
                else str(actor_user.role)
            )
        entry = AuditLog(
            actor_user_id=actor_user.id if actor_user else None,
            actor_email=actor_email or (actor_user.email if actor_user else None),
            actor_role=role_val,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            outcome=outcome,
            status_code=status_code,
            ip_address=ip_address,
            details=sanitize_audit_details(details),
        )
        db.add(entry)
        if commit:
            db.commit()
            db.refresh(entry)
        else:
            db.flush()
        return entry

