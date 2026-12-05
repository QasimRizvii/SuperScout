"""
SuperScout Backend — API v1 Router

Aggregates all v1 endpoint routers under the /api/v1 prefix.
"""
from fastapi import APIRouter

from app.api.v1.endpoints import (
    health,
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
)

router = APIRouter(prefix="/api/v1")

# ── System ─────────────────────────────────────────────────────────────────────
router.include_router(health.router)

# ── Phase 2, Step 4, Step 5, Step 6, Step 7 & Step 8 Routers ───────────────────
router.include_router(analytics.router, prefix="/players", tags=["Player Analytics"])
router.include_router(squads.router, prefix="/squads", tags=["Squad Intelligence"])
router.include_router(players.router, prefix="/players", tags=["Players"])
router.include_router(teams.router, prefix="/teams", tags=["Teams"])
router.include_router(venues.router, prefix="/venues", tags=["Venues"])
router.include_router(matches.router, prefix="/matches", tags=["Matches"])
router.include_router(auctions.router, prefix="/auctions", tags=["Auctions"])
router.include_router(scouting.router, prefix="/scouting", tags=["Scouting Intelligence"])
router.include_router(data_quality.router)
router.include_router(executive.router)
router.include_router(match_intelligence.router)
router.include_router(historical.router)
router.include_router(data_centre.router)
