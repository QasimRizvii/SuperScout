"""
SuperScout Backend — Phase 1 Historical Cricket Data API Endpoints

Provides paginated, sorted, filtered access to competitions, seasons, franchises,
squad memberships, team historical records, player historical career logs, and full
match scorecards.
"""
import math
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.historical import (
    CompetitionResponse,
    FranchiseDetailResponse,
    FranchiseResponse,
    MatchScorecardResponse,
    PlayerHistoryResponse,
    SeasonResponse,
    SquadMemberItem,
    TeamHistoryResponse,
)
from app.services.historical_service import HistoricalService

router = APIRouter()


@router.get("/competitions", response_model=PaginatedResponse[CompetitionResponse], tags=["Historical Data"])
def list_competitions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    items, total = HistoricalService.list_competitions(db, page=page, page_size=page_size, search=search)
    return PaginatedResponse[CompetitionResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/seasons", response_model=PaginatedResponse[SeasonResponse], tags=["Historical Data"])
def list_seasons(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    competition_id: Optional[int] = Query(None),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    items, total = HistoricalService.list_seasons(
        db, page=page, page_size=page_size, competition_id=competition_id, sort_dir=sort_dir
    )
    return PaginatedResponse[SeasonResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/franchises", response_model=PaginatedResponse[FranchiseResponse], tags=["Historical Data"])
def list_franchises(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    search: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    sort_by: str = Query("name", pattern="^(name|matches|wins)$"),
    sort_dir: str = Query("asc", pattern="^(asc|desc)$"),
    db: Session = Depends(get_db),
):
    items, total = HistoricalService.list_franchises(
        db,
        page=page,
        page_size=page_size,
        search=search,
        is_active=is_active,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )
    return PaginatedResponse[FranchiseResponse](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/franchises/{franchise_id}", response_model=FranchiseDetailResponse, tags=["Historical Data"])
def get_franchise(franchise_id: int, db: Session = Depends(get_db)):
    detail = HistoricalService.get_franchise_detail(db, franchise_id)
    if not detail:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Franchise with ID {franchise_id} not found",
        )
    return detail


@router.get("/teams/{team_id}/history", response_model=TeamHistoryResponse, tags=["Teams"])
def get_team_history(team_id: int, db: Session = Depends(get_db)):
    hist = HistoricalService.get_team_history(db, team_id)
    if not hist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Team with ID {team_id} not found",
        )
    return hist


@router.get("/teams/{team_id}/squad", response_model=PaginatedResponse[SquadMemberItem], tags=["Teams"])
def get_team_squad_memberships(
    team_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    season: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    items, total = HistoricalService.list_squad_memberships(
        db, page=page, page_size=page_size, team_id=team_id, season=season
    )
    return PaginatedResponse[SquadMemberItem](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/squad-memberships", response_model=PaginatedResponse[SquadMemberItem], tags=["Historical Data"])
def list_squad_memberships(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    team_id: Optional[int] = Query(None),
    franchise_id: Optional[int] = Query(None),
    season: Optional[str] = Query(None),
    player_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    items, total = HistoricalService.list_squad_memberships(
        db,
        page=page,
        page_size=page_size,
        team_id=team_id,
        franchise_id=franchise_id,
        season=season,
        player_id=player_id,
    )
    return PaginatedResponse[SquadMemberItem](
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@router.get("/players/{player_id}/history", response_model=PlayerHistoryResponse, tags=["Players"])
def get_player_history(player_id: int, db: Session = Depends(get_db)):
    hist = HistoricalService.get_player_history(db, player_id)
    if not hist:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Player with ID {player_id} not found",
        )
    return hist


@router.get("/matches/{match_id}/scorecard", response_model=MatchScorecardResponse, tags=["Matches"])
def get_match_scorecard(match_id: int, db: Session = Depends(get_db)):
    card = HistoricalService.get_match_scorecard(db, match_id)
    if not card:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Match with ID {match_id} not found",
        )
    return card

