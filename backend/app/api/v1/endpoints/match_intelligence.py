"""
SuperScout Backend — Match Intelligence & Tactical Decision Engine API Endpoints

Provides RESTful endpoints under /api/v1/match-intelligence for match context analysis,
batter vs bowler head-to-head matchups, bowling tactics, batting tactics,
and unified tactical decision support packages.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.auth.dependencies import require_permission
from app.services.auth.permissions import Permission
from app.services.auth.rate_limiter import rate_limit
from app.decision_engine.service import MatchDecisionEngineService
from app.decision_engine.exceptions import (
    InvalidMatchContextError,
    UnsupportedMatchFormatError,
    MatchupNotFoundError,
    InsufficientMatchupDataError,
    DecisionEngineError,
)
from app.decision_engine.schemas import (
    MatchContextInput,
    MatchContextSummary,
    MatchupAnalysisResponse,
    BowlingTacticsRequest,
    BowlingTacticsResponse,
    BattingTacticsRequest,
    BattingTacticsResponse,
    UnifiedTacticsRequest,
    UnifiedTacticsResponse,
)

router = APIRouter(prefix="/match-intelligence", tags=["Match Intelligence & Tactics"])


@router.post(
    "/context",
    response_model=MatchContextSummary,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("match_intelligence_compute", max_requests=60, window_seconds=60)),
    ],
    summary="Analyze live match situational context",
    description="Calculates current run rate, required run rate, balls remaining, match phase, and pressure index from live match payload.",
)
def analyze_match_context(
    payload: MatchContextInput,
    db: Session = Depends(get_db),
) -> MatchContextSummary:
    """Analyze situational match context and return run rates, phase, and pressure metrics."""
    service = MatchDecisionEngineService(db)
    try:
        return service.analyze_match_context(payload)
    except (InvalidMatchContextError, UnsupportedMatchFormatError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message)
    except DecisionEngineError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.get(
    "/matchups",
    response_model=MatchupAnalysisResponse,
    status_code=status.HTTP_200_OK,
    summary="Evaluate Batter vs Bowler Head-to-Head Matchup",
    description="Returns direct head-to-head statistics. Executes bowling style fallback when direct sample < 12 balls.",
)
def evaluate_matchup(
    batter_id: int = Query(..., ge=1, description="Batter Player ID"),
    bowler_id: int = Query(..., ge=1, description="Bowler Player ID"),
    db: Session = Depends(get_db),
) -> MatchupAnalysisResponse:
    """Evaluate batter vs bowler matchup using historical database records and style fallbacks."""
    service = MatchDecisionEngineService(db)
    try:
        return service.evaluate_matchup(batter_id, bowler_id)
    except MatchupNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=e.message)
    except InsufficientMatchupDataError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message)
    except DecisionEngineError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/tactics/bowling",
    response_model=BowlingTacticsResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("match_intelligence_compute", max_requests=60, window_seconds=60)),
    ],
    summary="Evaluate Bowling Tactical Options",
    description="Evaluates eligible bowlers enforcing format over quotas (24 balls in T20, 60 balls in ODI) and non-consecutive over rules.",
)
def evaluate_bowling_tactics(
    payload: BowlingTacticsRequest,
    db: Session = Depends(get_db),
) -> BowlingTacticsResponse:
    """Evaluate and rank available bowling options for current over/phase."""
    service = MatchDecisionEngineService(db)
    try:
        return service.evaluate_bowling_tactics(payload)
    except (InvalidMatchContextError, UnsupportedMatchFormatError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message)
    except DecisionEngineError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/tactics/batting",
    response_model=BattingTacticsResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("match_intelligence_compute", max_requests=60, window_seconds=60)),
    ],
    summary="Evaluate Batting Order & Entry Strategy",
    description="Recommends optimal batting role (Anchor, Accelerator, Finisher) and entry strategy based on match situation.",
)
def evaluate_batting_tactics(
    payload: BattingTacticsRequest,
    db: Session = Depends(get_db),
) -> BattingTacticsResponse:
    """Evaluate optimal next batter entry order and situational role recommendations."""
    service = MatchDecisionEngineService(db)
    try:
        return service.evaluate_batting_tactics(payload)
    except (InvalidMatchContextError, UnsupportedMatchFormatError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message)
    except DecisionEngineError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))


@router.post(
    "/recommendations",
    response_model=UnifiedTacticsResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("match_intelligence_compute", max_requests=60, window_seconds=60)),
    ],
    summary="Generate Unified Tactical Decision Support Package",
    description="Aggregates match context, matchups, bowling strategy, batting strategy, data trust audit, and Plan B contingencies.",
)
def generate_unified_recommendations(
    payload: UnifiedTacticsRequest,
    db: Session = Depends(get_db),
) -> UnifiedTacticsResponse:
    """Generate complete unified tactical recommendation package for decision support."""
    service = MatchDecisionEngineService(db)
    try:
        return service.generate_unified_tactics(payload)
    except (InvalidMatchContextError, UnsupportedMatchFormatError) as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=e.message)
    except DecisionEngineError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
