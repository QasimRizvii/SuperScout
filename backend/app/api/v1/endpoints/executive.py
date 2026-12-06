"""
Executive Intelligence REST API Endpoints.
"""

from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.services.auth.dependencies import require_permission
from app.services.auth.permissions import Permission
from app.services.auth.rate_limiter import rate_limit
from app.services.executive.executive_service import ExecutiveIntelligenceService
from app.services.executive.exceptions import ExecutiveResourceNotFoundException, InvalidScenarioException
from app.services.executive.schemas import (
    FranchiseOverviewResponse,
    ExecutiveSummaryResponse,
    DecisionPriorityResponse,
    RecommendationAggregationResponse,
    FranchiseAlertResponse,
    DataConfidenceOverviewResponse,
    ExecutiveScenarioRequest,
    ExecutiveScenarioResponse
)

router = APIRouter(prefix="/executive", tags=["Executive Intelligence"])


@router.get("/overview", response_model=FranchiseOverviewResponse)
def get_franchise_overview(
    team_id: int = Query(1, description="Franchise Team ID"),
    db: Session = Depends(get_db)
):
    """
    Returns franchise overview, squad strength rating, and role coverages.
    """
    service = ExecutiveIntelligenceService(db)
    try:
        return service.get_overview(team_id)
    except ExecutiveResourceNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/summary", response_model=ExecutiveSummaryResponse)
def get_executive_summary(
    team_id: int = Query(1, description="Franchise Team ID"),
    db: Session = Depends(get_db)
):
    """
    Returns aggregated top-level executive snapshot.
    """
    service = ExecutiveIntelligenceService(db)
    try:
        return service.get_summary(team_id)
    except ExecutiveResourceNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/priorities", response_model=DecisionPriorityResponse)
def get_decision_priorities(
    team_id: int = Query(1, description="Franchise Team ID"),
    db: Session = Depends(get_db)
):
    """
    Returns prioritized franchise decisions categorized by CRITICAL, HIGH, MEDIUM, and LOW.
    """
    service = ExecutiveIntelligenceService(db)
    try:
        return service.get_priorities(team_id)
    except ExecutiveResourceNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/recommendations", response_model=RecommendationAggregationResponse)
def get_aggregated_recommendations(
    team_id: Optional[int] = Query(None, description="Optional Franchise Team ID"),
    limit: int = Query(10, ge=1, le=100, description="Max recommendations"),
    db: Session = Depends(get_db)
):
    """
    Returns aggregated player recommendations with data trust disclaimers and decision scores.
    """
    service = ExecutiveIntelligenceService(db)
    return service.get_recommendations(team_id=team_id, limit=limit)


@router.get("/alerts", response_model=FranchiseAlertResponse)
def get_franchise_alerts(
    team_id: int = Query(1, description="Franchise Team ID"),
    db: Session = Depends(get_db)
):
    """
    Returns franchise alert items for squad gaps, budget risks, and data quality warnings.
    """
    service = ExecutiveIntelligenceService(db)
    try:
        return service.get_alerts(team_id)
    except ExecutiveResourceNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@router.get("/data-confidence", response_model=DataConfidenceOverviewResponse)
def get_data_confidence_overview(
    team_id: Optional[int] = Query(None, description="Optional Franchise Team ID"),
    db: Session = Depends(get_db)
):
    """
    Returns system and player-level data trust & confidence overview.
    """
    service = ExecutiveIntelligenceService(db)
    return service.get_data_confidence(team_id=team_id)


@router.post(
    "/scenarios",
    response_model=ExecutiveScenarioResponse,
    dependencies=[
        Depends(require_permission(Permission.SCENARIOS_RUN)),
        Depends(rate_limit("scenarios_executive", max_requests=30, window_seconds=60)),
    ],
)
def run_executive_scenario(
    request: ExecutiveScenarioRequest,
    db: Session = Depends(get_db)
):
    """
    Executes what-if scenario simulations (acquire/lose player, overpay, budget changes).
    """
    service = ExecutiveIntelligenceService(db)
    try:
        return service.run_scenario(request)
    except ExecutiveResourceNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except InvalidScenarioException as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
