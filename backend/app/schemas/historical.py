"""
SuperScout Backend — Phase 1 Historical Cricket Data Pydantic Schemas
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class CompetitionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    short_name: Optional[str] = None
    match_type: str
    country: Optional[str] = None
    organizer: Optional[str] = None
    seasons_count: int = 0
    matches_count: int = 0


class SeasonResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    competition_id: int
    competition_name: Optional[str] = None
    name: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    match_count: int = 0
    innings_count: int = 0
    deliveries_count: int = 0


class FranchiseTeamItem(BaseModel):
    id: int
    name: str
    abbreviation: Optional[str] = None
    is_active: bool
    matches_played: int = 0


class FranchiseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    canonical_name: str
    short_name: str
    city: Optional[str] = None
    country: str
    founded_year: Optional[int] = None
    is_active: bool
    teams_count: int = 0
    total_matches: int = 0
    total_wins: int = 0


class FranchiseDetailResponse(FranchiseResponse):
    teams: List[FranchiseTeamItem] = Field(default_factory=list)
    seasons_active: List[str] = Field(default_factory=list)


class PlayerSeasonStatItem(BaseModel):
    season: str
    team_names: List[str] = Field(default_factory=list)
    role_observed: Optional[str] = None
    matches: int = 0
    batting_innings: int = 0
    runs: int = 0
    balls_faced: int = 0
    highest_score: int = 0
    fours: int = 0
    sixes: int = 0
    strike_rate: float = 0.0
    bowling_innings: int = 0
    overs_bowled: float = 0.0
    wickets: int = 0
    runs_conceded: int = 0
    economy: float = 0.0
    catches: int = 0
    stumpings: int = 0
    run_outs: int = 0


class PlayerHistoryResponse(BaseModel):
    player_id: int
    name: str
    cricsheet_id: Optional[str] = None
    role: str
    is_wicketkeeper: bool
    nationality: Optional[str] = None
    career_matches: int = 0
    career_runs: int = 0
    career_balls_faced: int = 0
    career_strike_rate: float = 0.0
    career_wickets: int = 0
    career_runs_conceded: int = 0
    career_economy: float = 0.0
    career_catches: int = 0
    career_stumpings: int = 0
    teams_represented: List[str] = Field(default_factory=list)
    seasons: List[PlayerSeasonStatItem] = Field(default_factory=list)


class TeamSeasonRecord(BaseModel):
    season: str
    matches: int = 0
    wins: int = 0
    losses: int = 0
    ties_or_nr: int = 0
    win_pct: float = 0.0


class TeamHistoryResponse(BaseModel):
    team_id: int
    name: str
    short_name: Optional[str] = None
    abbreviation: Optional[str] = None
    franchise_id: Optional[int] = None
    franchise_name: Optional[str] = None
    is_active: bool
    total_matches: int = 0
    total_wins: int = 0
    win_pct: float = 0.0
    seasons: List[TeamSeasonRecord] = Field(default_factory=list)


class SquadMemberItem(BaseModel):
    player_id: int
    player_name: str
    cricsheet_id: Optional[str] = None
    season: str
    team_id: int
    team_name: str
    franchise_name: Optional[str] = None
    role_in_season: Optional[str] = None
    matches_played: int = 0
    membership_source: str


class ScorecardBatterItem(BaseModel):
    player_id: int
    player_name: str
    batting_position: Optional[int] = None
    runs: int
    balls_faced: int
    fours: int
    sixes: int
    strike_rate: Optional[float] = None
    dismissal_type: Optional[str] = None


class ScorecardBowlerItem(BaseModel):
    player_id: int
    player_name: str
    overs: float
    maidens: int
    runs_conceded: int
    wickets: int
    wides: int
    no_balls: int
    economy: Optional[float] = None


class ScorecardInningsItem(BaseModel):
    innings_id: int
    innings_number: int
    batting_team_id: int
    batting_team_name: str
    bowling_team_id: int
    bowling_team_name: str
    total_runs: int
    wickets: int
    overs: float
    run_rate: Optional[float] = None
    extras: int
    is_super_over: bool
    batting: List[ScorecardBatterItem] = Field(default_factory=list)
    bowling: List[ScorecardBowlerItem] = Field(default_factory=list)


class MatchScorecardResponse(BaseModel):
    match_id: int
    external_id: Optional[str] = None
    season: str
    competition: str
    match_date: date
    venue_id: Optional[int] = None
    venue_name: Optional[str] = None
    team_1_id: int
    team_1_name: str
    team_2_id: int
    team_2_name: str
    winner_team_id: Optional[int] = None
    winner_team_name: Optional[str] = None
    outcome_result: Optional[str] = None
    result_description: Optional[str] = None
    innings: List[ScorecardInningsItem] = Field(default_factory=list)
