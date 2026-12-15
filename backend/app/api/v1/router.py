"""
SuperScout Backend — API v1 Router

Aggregates all v1 endpoint routers under the /api/v1 prefix with centralized
authentication and RBAC permission boundaries.
"""
from fastapi import APIRouter, Depends

from app.api.v1.endpoints import (
    health,
    auth,
    admin,
    players,
    teams,
    venues,
    matches,
    auctions,
    analytics,
    squads,
    scouting,
    data_quality,
    executive,
    match_intelligence,
    historical,
    data_centre,
    stadium_analytics,
)
from app.services.auth.dependencies import require_permission
from app.services.auth.permissions import Permission

router = APIRouter(prefix="/api/v1")

# ── Public System & Authentication ─────────────────────────────────────────────
router.include_router(health.router)
router.include_router(auth.router)

# ── Administrator-Only Governance ──────────────────────────────────────────────
router.include_router(admin.router)

# ── Authenticated Read-Only & Analytics Modules ────────────────────────────────
router.include_router(
    analytics.router,
    prefix="/players",
    tags=["Player Analytics"],
    dependencies=[Depends(require_permission(Permission.ANALYTICS_READ))],
)
router.include_router(
    players.router,
    prefix="/players",
    tags=["Players"],
    dependencies=[Depends(require_permission(Permission.HISTORICAL_READ))],
)
router.include_router(
    teams.router,
    prefix="/teams",
    tags=["Teams"],
    dependencies=[Depends(require_permission(Permission.HISTORICAL_READ))],
)
router.include_router(
    venues.router,
    prefix="/venues",
    tags=["Venues"],
    dependencies=[Depends(require_permission(Permission.HISTORICAL_READ))],
)
router.include_router(
    matches.router,
    prefix="/matches",
    tags=["Matches"],
    dependencies=[Depends(require_permission(Permission.HISTORICAL_READ))],
)
router.include_router(
    historical.router,
    dependencies=[Depends(require_permission(Permission.HISTORICAL_READ))],
)

# ── Role-Protected Decision Support, Scouting & Data Intelligence ──────────────
router.include_router(
    squads.router,
    prefix="/squads",
    tags=["Squad Intelligence"],
    dependencies=[Depends(require_permission(Permission.ANALYTICS_READ))],
)
router.include_router(
    auctions.router,
    prefix="/auctions",
    tags=["Auctions"],
    dependencies=[Depends(require_permission(Permission.ANALYTICS_READ))],
)
router.include_router(
    scouting.router,
    prefix="/scouting",
    tags=["Scouting Intelligence"],
    dependencies=[Depends(require_permission(Permission.SCOUTING_READ))],
)
router.include_router(
    data_quality.router,
    dependencies=[Depends(require_permission(Permission.DATA_QUALITY_READ))],
)
router.include_router(
    executive.router,
    dependencies=[Depends(require_permission(Permission.EXECUTIVE_READ))],
)
router.include_router(
    match_intelligence.router,
    dependencies=[Depends(require_permission(Permission.ANALYTICS_READ))],
)
router.include_router(data_centre.router)
router.include_router(stadium_analytics.router)
