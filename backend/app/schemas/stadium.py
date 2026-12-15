"""
SuperScout Backend — AI Stadium Intelligence & Dynamic Field Placement Schemas
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# ── Stadium Profile Schemas ───────────────────────────────────────────────────

class StadiumProfileBase(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    name: str = Field(..., min_length=2, max_length=160)
    short_name: str = Field(..., min_length=2, max_length=40)
    city: str = Field(..., min_length=2, max_length=100)
    country: str = Field(..., min_length=2, max_length=100)
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    timezone: str = Field(default="UTC", max_length=64)
    capacity: Optional[int] = Field(None, ge=0)
    pitch_orientation_deg: float = Field(default=0.0, ge=0.0, lt=360.0)
    north_end_name: Optional[str] = Field(None, max_length=100)
    south_end_name: Optional[str] = Field(None, max_length=100)
    boundary_straight_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_square_off_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_square_leg_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_fine_leg_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_third_man_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    dimensions_verified: bool = False
    boundary_notes: Optional[str] = None
    pitch_surface_type: Optional[str] = Field(None, max_length=120)
    pitch_slope_notes: Optional[str] = None
    default_pace_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    default_spin_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    default_bounce_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    default_seam_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    metadata_source: Optional[str] = Field(None, max_length=180)
    model_variant: str = Field(default="international_bowl", max_length=50)
    is_active: bool = True


class StadiumProfileCreate(StadiumProfileBase):
    code: str = Field(..., min_length=2, max_length=80)
    venue_id: Optional[int] = None


class StadiumProfileUpdate(BaseModel):
    model_config = ConfigDict(protected_namespaces=())

    name: Optional[str] = Field(None, min_length=2, max_length=160)
    short_name: Optional[str] = Field(None, min_length=2, max_length=40)
    city: Optional[str] = Field(None, min_length=2, max_length=100)
    country: Optional[str] = Field(None, min_length=2, max_length=100)
    latitude: Optional[float] = Field(None, ge=-90.0, le=90.0)
    longitude: Optional[float] = Field(None, ge=-180.0, le=180.0)
    timezone: Optional[str] = Field(None, max_length=64)
    capacity: Optional[int] = Field(None, ge=0)
    pitch_orientation_deg: Optional[float] = Field(None, ge=0.0, lt=360.0)
    north_end_name: Optional[str] = Field(None, max_length=100)
    south_end_name: Optional[str] = Field(None, max_length=100)
    boundary_straight_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_square_off_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_square_leg_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_fine_leg_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    boundary_third_man_m: Optional[float] = Field(None, ge=45.0, le=120.0)
    dimensions_verified: Optional[bool] = None
    boundary_notes: Optional[str] = None
    pitch_surface_type: Optional[str] = Field(None, max_length=120)
    pitch_slope_notes: Optional[str] = None
    default_pace_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    default_spin_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    default_bounce_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    default_seam_rating: Optional[float] = Field(None, ge=0.0, le=10.0)
    metadata_source: Optional[str] = Field(None, max_length=180)
    model_variant: Optional[str] = Field(None, max_length=50)
    is_active: Optional[bool] = None


class StadiumHistoricalSummary(BaseModel):
    matches_recorded: int = 0
    avg_first_innings_score: Optional[float] = None
    avg_second_innings_score: Optional[float] = None
    chase_win_pct: Optional[float] = None
    highest_team_total: Optional[int] = None
    lowest_team_total: Optional[int] = None
    powerplay_avg_runs: Optional[float] = None
    pace_economy: Optional[float] = None
    spin_economy: Optional[float] = None
    pace_wicket_share_pct: Optional[float] = None
    spin_wicket_share_pct: Optional[float] = None
    data_source_label: str = "PostgreSQL Cricsheet IPL Historical Archive"


class StadiumProfileResponse(StadiumProfileBase):
    model_config = ConfigDict(from_attributes=True, protected_namespaces=())

    id: int
    code: str
    venue_id: Optional[int] = None
    historical_summary: Optional[StadiumHistoricalSummary] = None
    created_at: datetime
    updated_at: datetime


# ── Weather & Wind Schemas ────────────────────────────────────────────────────

class HourlyForecastPoint(BaseModel):
    time_iso: str
    temperature_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    rain_probability_pct: Optional[float] = None
    precipitation_mm: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    cloud_cover_pct: Optional[float] = None
    visibility_km: Optional[float] = None
    condition: str = "Unavailable"


class WeatherIntelligenceResponse(BaseModel):
    stadium_id: int
    stadium_name: str
    provider_name: str
    status: str  # live | unavailable
    error_message: Optional[str] = None
    fetched_at: str
    timezone: str
    temperature_c: Optional[float] = None
    feels_like_c: Optional[float] = None
    humidity_pct: Optional[float] = None
    pressure_hpa: Optional[float] = None
    cloud_cover_pct: Optional[float] = None
    rain_probability_pct: Optional[float] = None
    rainfall_mm: Optional[float] = None
    visibility_km: Optional[float] = None
    wind_speed_kmh: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    condition: str = "Unavailable"
    hourly_forecast: List[HourlyForecastPoint] = Field(default_factory=list)
    match_window_summary: Optional[str] = None


class WindAnalysisRequest(BaseModel):
    stadium_id: int
    wind_speed_kmh: Optional[float] = Field(None, ge=0.0, le=150.0)
    wind_direction_deg: Optional[float] = Field(None, ge=0.0, lt=360.0)
    humidity_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    cloud_cover_pct: Optional[float] = Field(None, ge=0.0, le=100.0)
    bowling_end: str = Field(default="north", pattern="^(north|south)$")
    bowler_type: str = Field(default="right_arm_fast")
    delivery_type: str = Field(default="outswinger")


class WindEffectItem(BaseModel):
    factor: str
    assessment: str
    impact_level: str  # Low | Moderate | Notable | Context-Dependent
    explanation: str


class WindAnalysisResponse(BaseModel):
    stadium_id: int
    pitch_orientation_deg: float
    bowling_end: str
    wind_speed_kmh: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    compass_cardinal: str
    relative_angle_deg: Optional[float] = None
    headwind_kmh: Optional[float] = None
    tailwind_kmh: Optional[float] = None
    crosswind_kmh: Optional[float] = None
    crosswind_side: str  # Into Offside (RHB) | Into Legside (RHB) | Neutral | Unavailable
    preferred_end_hint: str
    contextual_disclaimer: str
    effects: List[WindEffectItem] = Field(default_factory=list)


# ── Pitch Condition Analysis Schemas ──────────────────────────────────────────

class PitchConditionResponse(BaseModel):
    stadium_id: int
    stadium_name: str
    format: str
    primary_label: str  # Batting-Friendly | Bowling-Friendly | Balanced | Pace-Friendly | Spin-Friendly | Insufficient Data
    verified_surface_type: Optional[str] = None
    verified_historical_stats: StadiumHistoricalSummary
    assessed_characteristics: Dict[str, Optional[float]] = Field(default_factory=dict)
    format_notes: str
    deterioration_outlook: str
    data_separation_note: str


# ── Batsman, Bowler & Opponent Weakness Schemas ───────────────────────────────

class PhaseStatSplit(BaseModel):
    phase: str
    balls: int
    runs: int
    dismissals: int
    strike_rate: float
    dot_pct: float
    boundary_pct: float
    economy: Optional[float] = None


class ScoringZoneEstimate(BaseModel):
    zone: str
    angle_center_deg: float
    tendency_score: float  # 0-100 tactical weight (estimated, not raw hawk-eye)
    is_boundary_zone: bool
    basis: str


class BatsmanIntelResponse(BaseModel):
    player_id: int
    player_name: str
    photo_url: Optional[str] = None
    role: str
    batting_hand: Optional[str] = None
    batting_style: Optional[str] = None
    inferred_batting_position: Optional[int] = None
    sample_matches: int = 0
    sample_balls: int = 0
    runs: int = 0
    average: Optional[float] = None
    strike_rate: float = 0.0
    boundary_pct: float = 0.0
    dot_ball_pct: float = 0.0
    rotation_pct: float = 0.0
    dismissals: int = 0
    dismissal_breakdown: Dict[str, int] = Field(default_factory=dict)
    recent_form_runs: List[int] = Field(default_factory=list)
    phase_splits: List[PhaseStatSplit] = Field(default_factory=list)
    vs_pace: Optional[PhaseStatSplit] = None
    vs_spin: Optional[PhaseStatSplit] = None
    estimated_zones: List[ScoringZoneEstimate] = Field(default_factory=list)
    data_availability_note: str


class BowlerIntelResponse(BaseModel):
    player_id: int
    player_name: str
    photo_url: Optional[str] = None
    role: str
    bowling_style: Optional[str] = None
    bowling_arm: Optional[str] = None
    sample_matches: int = 0
    balls_bowled: int = 0
    overs_bowled: float = 0.0
    runs_conceded: int = 0
    wickets: int = 0
    economy: float = 0.0
    bowling_average: Optional[float] = None
    bowling_strike_rate: Optional[float] = None
    dot_ball_pct: float = 0.0
    boundary_conceded_pct: float = 0.0
    wides: int = 0
    no_balls: int = 0
    recent_form_wickets: List[int] = Field(default_factory=list)
    phase_splits: List[PhaseStatSplit] = Field(default_factory=list)
    head_to_head_vs_batter: Optional[Dict[str, Any]] = None
    recommended_deliveries: List[Dict[str, str]] = Field(default_factory=list)
    data_availability_note: str


class OpponentWeaknessItem(BaseModel):
    category: str
    title: str
    weakness_score_pct: Optional[float] = None
    sample_balls: int
    runs: int
    dismissals: int
    strike_rate: float
    dot_pct: float
    boundary_pct: float
    historical_period: Optional[str] = None
    confidence: str  # High | Medium | Low | Insufficient Sample
    recommendation: str
    methodology: str


class OpponentWeaknessResponse(BaseModel):
    batter_id: int
    batter_name: str
    bowler_id: Optional[int] = None
    vulnerabilities: List[OpponentWeaknessItem] = Field(default_factory=list)
    evidence_summary: str


# ── Field Placement, Rules Validation & Bowling Strategy Schemas ──────────────

class FielderMarkerSchema(BaseModel):
    id: str = Field(..., min_length=1, max_length=40)
    name: str = Field(default="Fielder", max_length=80)
    position: str = Field(..., min_length=2, max_length=60)
    x: float = Field(..., ge=-95.0, le=95.0)
    z: float = Field(..., ge=-95.0, le=95.0)
    zone: str = Field(default="ring")
    distance_m: float = Field(default=30.0, ge=0.0, le=120.0)
    purpose: str = Field(default="")
    shot_restricted: Optional[str] = None
    zone_protected: Optional[str] = None
    risk_introduced: Optional[str] = None
    tactical_advantage: Optional[str] = None
    is_valid: bool = True
    violation_reason: Optional[str] = None


class CompetitionRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    format: str
    phase: str
    over_start: int
    over_end: Optional[int] = None
    max_outside_circle: Optional[int] = None
    min_inside_circle: Optional[int] = None
    max_behind_square_leg: int
    max_behind_square_off: Optional[int] = None
    circle_radius_yards: float
    rule_scope: str
    law_reference: Optional[str] = None
    notes: Optional[str] = None
    is_active: bool


class CompetitionRuleUpdateRequest(BaseModel):
    max_outside_circle: Optional[int] = Field(None, ge=0, le=9)
    min_inside_circle: Optional[int] = Field(None, ge=0, le=9)
    max_behind_square_leg: Optional[int] = Field(None, ge=0, le=9)
    notes: Optional[str] = None
    is_active: Optional[bool] = None


class FieldValidationViolation(BaseModel):
    code: str
    severity: str  # critical | warning
    scope: str
    message: str
    affected_fielder_ids: List[str] = Field(default_factory=list)
    suggested_fix: str


class FieldValidationRequest(BaseModel):
    stadium_id: int
    format: str = Field(default="T20")
    over_number: int = Field(default=7, ge=1, le=90)
    rule_code: Optional[str] = None
    bowling_end: str = Field(default="north", pattern="^(north|south)$")
    fielders: List[FielderMarkerSchema]


class FieldValidationResponse(BaseModel):
    is_legal: bool
    rule_applied: CompetitionRuleResponse
    total_fielders: int
    inside_circle_count: int
    outside_circle_count: int
    behind_square_leg_count: int
    violations: List[FieldValidationViolation] = Field(default_factory=list)
    corrected_fielders: Optional[List[FielderMarkerSchema]] = None


class FieldRecommendationRequest(BaseModel):
    stadium_id: int
    format: str = Field(default="T20")
    innings_number: int = Field(default=1, ge=1, le=4)
    striker_id: Optional[int] = None
    non_striker_id: Optional[int] = None
    bowler_id: Optional[int] = None
    batter_hand: str = Field(default="RHB", pattern="^(RHB|LHB)$")
    bowler_style: str = Field(default="right_arm_fast")
    bowling_end: str = Field(default="north", pattern="^(north|south)$")
    over_number: int = Field(default=7, ge=1, le=90)
    current_score: int = Field(default=52, ge=0)
    wickets_lost: int = Field(default=1, ge=0, le=10)
    target_score: Optional[int] = Field(None, ge=1)
    strategy_mode: str = Field(
        default="balanced",
        pattern="^(aggressive|defensive|balanced|boundary_protection|wicket_taking|custom)$",
    )
    rule_code: Optional[str] = None
    wind_speed_kmh: Optional[float] = None
    wind_direction_deg: Optional[float] = None
    recent_balls: List[Dict[str, Any]] = Field(default_factory=list)


class OverPlanItem(BaseModel):
    ball_number: int
    line: str
    length: str
    delivery_type: str
    target_zone: str
    reasoning: str
    confidence: str


class BowlingStrategyResponse(BaseModel):
    recommended_end: str
    primary_line: str
    primary_length: str
    primary_delivery: str
    variations: List[str] = Field(default_factory=list)
    change_of_bowler_advice: Optional[str] = None
    over_plan: List[OverPlanItem] = Field(default_factory=list)
    overall_confidence: str
    reasoning_summary: str


class FieldRecommendationResponse(BaseModel):
    stadium_id: int
    stadium_name: str
    format: str
    strategy_mode: str
    bowling_end: str
    batter_hand: str
    required_run_rate: Optional[float] = None
    fielders: List[FielderMarkerSchema]
    validation: FieldValidationResponse
    bowling_strategy: BowlingStrategyResponse
    wind_summary: WindAnalysisResponse
    tactical_summary: str
    confidence_score: float


class FieldConfigSaveRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=160)
    stadium_id: int
    format: str = Field(default="T20")
    strategy_mode: str = Field(default="custom")
    rule_code: str = Field(default="IPL_T20_NON_PP")
    batter_id: Optional[int] = None
    bowler_id: Optional[int] = None
    bowling_end: str = Field(default="north", pattern="^(north|south)$")
    innings_number: int = Field(default=1, ge=1, le=4)
    over_number: int = Field(default=7, ge=1, le=90)
    current_score: int = Field(default=52, ge=0)
    wickets_lost: int = Field(default=1, ge=0, le=10)
    target_score: Optional[int] = None
    fielders: List[FielderMarkerSchema]
    tactical_summary: Optional[str] = None


class FieldConfigSavedResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    stadium_id: int
    format: str
    strategy_mode: str
    rule_code: str
    batter_id: Optional[int] = None
    bowler_id: Optional[int] = None
    bowling_end: str
    innings_number: int
    over_number: int
    current_score: int
    wickets_lost: int
    target_score: Optional[int] = None
    fielders: List[Dict[str, Any]]
    is_legal: bool
    validation_summary: Optional[Dict[str, Any]] = None
    tactical_summary: Optional[str] = None
    created_by_user_id: Optional[int] = None
    created_at: datetime


class PlatformConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    weather_provider: str
    cricket_data_provider: str
    live_match_provider: str
    ai_explanation_mode: str
    weather_api_key_configured: bool = False
    cricket_api_key_configured: bool = False
    updated_at: Optional[datetime] = None


class PlatformConfigUpdateRequest(BaseModel):
    weather_provider: Optional[str] = Field(None, pattern="^(open_meteo|openweathermap)$")
    cricket_data_provider: Optional[str] = Field(None, pattern="^(cricsheet_postgres|cricapi)$")
    live_match_provider: Optional[str] = Field(None, pattern="^(manual|cricapi)$")
    ai_explanation_mode: Optional[str] = Field(None, pattern="^(statistical_tactical|strict_historical)$")
