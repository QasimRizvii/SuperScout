"""
SuperScout Backend — Match Decision Engine Pydantic Schemas

Data structures and validation models for match context, batter-bowler matchups,
bowling tactics, batting tactics, and unified tactical recommendations.
Enforces cricket rule boundaries, overs notation validation, and explicit missing-data disclaimers.
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.models.enums import MatchType


class MatchContextInput(BaseModel):
    """Input payload representing live or simulated match situational state."""
    match_type: MatchType = Field(MatchType.T20, description="Match format (T20, ODI, Test, T10)")
    venue_id: Optional[int] = Field(None, ge=1, description="Venue ID for pitch/ground factors")
    pitch_type: Optional[str] = Field(None, max_length=100, description="Pitch condition e.g. spin_friendly, pace_bounce")
    innings_number: int = Field(1, ge=1, le=4, description="Innings number (1 to 4)")
    current_score: int = Field(0, ge=0, description="Runs scored so far in current innings")
    wickets_lost: int = Field(0, ge=0, le=10, description="Wickets lost so far (0 to 10)")
    overs_bowled: float = Field(0.0, ge=0.0, description="Overs bowled e.g. 14.2 (fractional part is balls 0-5)")
    target_runs: Optional[int] = Field(None, ge=1, description="Target runs required if 2nd innings chase")
    batting_team_id: Optional[int] = Field(None, ge=1, description="Team ID currently batting")
    bowling_team_id: Optional[int] = Field(None, ge=1, description="Team ID currently bowling")

    @field_validator("overs_bowled")
    @classmethod
    def validate_cricket_overs_notation(cls, v: float) -> float:
        """Validates that fractional digit of overs represents valid delivered balls (0 to 5)."""
        if v < 0.0:
            raise ValueError("Overs bowled cannot be negative.")
        full_overs = int(v)
        part_balls = int(round((v - full_overs) * 10))
        if part_balls > 5:
            raise ValueError(
                f"Invalid cricket overs notation: {v}. Fractional digit represents balls delivered (0 to 5)."
            )
        return v


class MatchContextSummary(BaseModel):
    """Calculated match situational summary."""
    model_config = ConfigDict(from_attributes=True)

    match_type: MatchType
    innings_number: int
    current_score: int
    wickets_lost: int
    overs_bowled: float
    total_balls_bowled: int = Field(..., ge=0)
    balls_remaining: int = Field(..., ge=0)
    current_run_rate: float = Field(..., ge=0.0)
    required_run_rate: Optional[float] = Field(None, ge=0.0)
    wickets_in_hand: int = Field(..., ge=0, le=10)
    match_phase: str = Field(..., description="POWERPLAY, MIDDLE, or DEATH")
    pressure_index: float = Field(..., ge=0.0, le=100.0, description="Heuristic situational pressure index (0 to 100)")
    situation_status: str = Field(..., description="COMMANDING, BALANCED, PRESSURE, or CRITICAL")
    data_completeness_flag: bool = True
    missing_data_reason: Optional[str] = None


class MatchupQueryRequest(BaseModel):
    """Query parameters for evaluating a head-to-head batter vs bowler matchup."""
    batter_id: int = Field(..., ge=1, description="Batter Player ID")
    bowler_id: int = Field(..., ge=1, description="Bowler Player ID")


class MatchupAnalysisResponse(BaseModel):
    """Head-to-head matchup statistics response with data confidence rating and style fallback."""
    model_config = ConfigDict(from_attributes=True)

    batter_id: int
    batter_name: str
    bowler_id: int
    bowler_name: str
    matches: int = Field(0, ge=0)
    balls: int = Field(0, ge=0)
    runs: int = Field(0, ge=0)
    dismissals: int = Field(0, ge=0)
    strike_rate: Optional[float] = Field(None, ge=0.0)
    average: Optional[float] = Field(None, ge=0.0)
    dot_ball_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    boundary_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    confidence_level: str = Field("NO_DATA", description="HIGH, MEDIUM, LOW, or NO_DATA")
    sample_size_description: str
    is_fallback_style_matchup: bool = False
    style_matchup_note: Optional[str] = None
    has_sufficient_data: bool = True
    data_availability_reason: Optional[str] = None


class BowlerOptionInput(BaseModel):
    """Bowler resource status input."""
    player_id: int = Field(..., ge=1)
    overs_bowled_so_far: float = Field(0.0, ge=0.0)
    is_available: bool = True

    @field_validator("overs_bowled_so_far")
    @classmethod
    def validate_overs_notation(cls, v: float) -> float:
        if v < 0.0:
            raise ValueError("Overs bowled cannot be negative.")
        full_overs = int(v)
        part_balls = int(round((v - full_overs) * 10))
        if part_balls > 5:
            raise ValueError(
                f"Invalid cricket overs notation: {v}. Fractional digit represents balls delivered (0 to 5)."
            )
        return v


class BowlingTacticsRequest(BaseModel):
    """Input parameters for evaluating bowling options."""
    context: MatchContextInput
    available_bowlers: List[BowlerOptionInput]
    last_bowler_id: Optional[int] = Field(None, ge=1, description="ID of bowler who bowled previous over")
    current_batter_ids: List[int] = Field(default_factory=list, description="IDs of batters at crease")


class BowlingOptionRecommendation(BaseModel):
    """Evaluated bowling recommendation candidate."""
    model_config = ConfigDict(from_attributes=True)

    bowler_id: int
    bowler_name: str
    bowling_style: Optional[str] = None
    overs_bowled_so_far: float
    remaining_quota_overs: float
    recommended_overs: float = 1.0
    heuristic_suitability_score: float = Field(
        ..., ge=0.0, le=100.0, description="Heuristic score (0-100), not a guaranteed probability of success."
    )
    expected_economy_min: float
    expected_economy_max: float
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    key_rationale: str
    risk_assessment: str
    is_consecutive_over_compliant: bool = True


class DisqualifiedBowlerInfo(BaseModel):
    """Information regarding a bowler disqualified from bowling next over."""
    bowler_id: int
    bowler_name: Optional[str] = None
    reason: str


class BowlingTacticsResponse(BaseModel):
    """Evaluation response for bowling strategy."""
    model_config = ConfigDict(from_attributes=True)

    primary_recommendation: Optional[BowlingOptionRecommendation] = None
    alternative_options: List[BowlingOptionRecommendation] = Field(default_factory=list)
    disqualified_bowlers: List[DisqualifiedBowlerInfo] = Field(default_factory=list)


class BatterOptionInput(BaseModel):
    """Batter resource status input."""
    player_id: int = Field(..., ge=1)
    is_out: bool = False
    batting_position: Optional[int] = Field(None, ge=1)


class BattingTacticsRequest(BaseModel):
    """Input parameters for evaluating batting entry strategy."""
    context: MatchContextInput
    available_batters: List[BatterOptionInput]
    active_bowler_id: Optional[int] = Field(None, ge=1)


class BattingOptionRecommendation(BaseModel):
    """Evaluated batting recommendation candidate."""
    model_config = ConfigDict(from_attributes=True)

    batter_id: int
    batter_name: str
    batting_style: Optional[str] = None
    recommended_role: str = Field(..., description="Anchor, Accelerator, or Finisher")
    target_strike_rate_min: float
    target_strike_rate_max: float
    bowler_targets_to_attack: List[str] = Field(default_factory=list)
    bowler_targets_to_respect: List[str] = Field(default_factory=list)
    confidence_score: float = Field(..., ge=0.0, le=1.0)
    key_rationale: str
    risk_assessment: str


class BattingTacticsResponse(BaseModel):
    """Evaluation response for batting strategy."""
    model_config = ConfigDict(from_attributes=True)

    primary_recommendation: Optional[BattingOptionRecommendation] = None
    next_in_order_recommendations: List[BattingOptionRecommendation] = Field(default_factory=list)


class UnifiedTacticsRequest(BaseModel):
    """Comprehensive input payload for unified decision support package."""
    context: MatchContextInput
    available_bowlers: List[BowlerOptionInput]
    last_bowler_id: Optional[int] = Field(None, ge=1)
    current_batter_ids: List[int] = Field(default_factory=list)
    available_batters: List[BatterOptionInput] = Field(default_factory=list)
    active_bowler_id: Optional[int] = Field(None, ge=1)


class UnifiedTacticsResponse(BaseModel):
    """Unified decision support package combining context, matchups, tactics, audit, and Plan B."""
    model_config = ConfigDict(from_attributes=True)

    match_context: MatchContextSummary
    key_matchups: List[MatchupAnalysisResponse] = Field(default_factory=list)
    bowling_strategy: BowlingTacticsResponse
    batting_strategy: BattingTacticsResponse
    data_confidence_audit: Dict[str, Any]
    plan_b_contingencies: List[str] = Field(default_factory=list)
