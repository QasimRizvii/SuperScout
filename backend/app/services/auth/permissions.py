"""
SuperScout Backend — Centralized RBAC Permission Policy

Defines fine-grained application capabilities and maps each of the four system
roles (admin, scout, analyst, read_only) to its permitted actions.
"""
from enum import Enum
from typing import Dict, FrozenSet, Union

from app.models.enums import UserRole


class Permission(str, Enum):
    HISTORICAL_READ = "historical:read"
    ANALYTICS_READ = "analytics:read"
    SCOUTING_READ = "scouting:read"
    SCOUTING_WRITE = "scouting:write"
    EXECUTIVE_READ = "executive:read"
    SCENARIOS_RUN = "scenarios:run"
    DATA_QUALITY_READ = "data_quality:read"
    DATA_CENTRE_READ = "data_centre:read"
    PROVENANCE_WRITE = "provenance:write"
    INGESTION_RUN = "ingestion:run"
    USERS_MANAGE = "users:manage"
    AUDIT_READ = "audit:read"


ROLE_PERMISSIONS: Dict[UserRole, FrozenSet[Permission]] = {
    UserRole.ADMIN: frozenset(Permission),
    UserRole.SCOUT: frozenset(
        {
            Permission.HISTORICAL_READ,
            Permission.ANALYTICS_READ,
            Permission.SCOUTING_READ,
            Permission.SCOUTING_WRITE,
            Permission.EXECUTIVE_READ,
            Permission.SCENARIOS_RUN,
        }
    ),
    UserRole.ANALYST: frozenset(
        {
            Permission.HISTORICAL_READ,
            Permission.ANALYTICS_READ,
            Permission.SCOUTING_READ,
            Permission.EXECUTIVE_READ,
            Permission.SCENARIOS_RUN,
            Permission.DATA_QUALITY_READ,
            Permission.DATA_CENTRE_READ,
        }
    ),
    UserRole.READ_ONLY: frozenset(
        {
            Permission.HISTORICAL_READ,
            Permission.ANALYTICS_READ,
        }
    ),
}


def has_permission(role: Union[UserRole, str], permission: Permission) -> bool:
    """Return True if the supplied role grants the requested permission."""
    try:
        resolved = role if isinstance(role, UserRole) else UserRole(str(role))
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(resolved, frozenset())

