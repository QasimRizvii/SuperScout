"""
SuperScout Backend — Executive Intelligence Schemas

Frontend-ready strongly typed Pydantic models for executive decision support.
"""
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# ── Franchise Overview Schemas ────────────────────────────────────────────────

class RoleCoverageSummary(BaseModel):
    role_name: str
    target_count: int
    current_count: int
    coverage_pct: float
    status: str  # ADEQUATE, WEAK, CRITICAL_GAP, EXCESSIVE


class FranchiseOverviewResponse(BaseModel):
    team_id: int
    team_name: str
    total_players: int
    domestic_count: int
    overseas_count: int
    total_purse: float
    remaining_purse: float
    squad_strength_score: float  # 0 to 100
    squad_balance_score: float   # 0 to 100
    batting_strength: float      # 0 to 100
    bowling_strength: float      # 0 to 100
    role_coverages: List[RoleCoverageSummary] = Field(default_factory=list)
    critical_gaps_count: int
    summary_notes: List[str] = Field(default_factory=list)


# ── Decision Priority Schemas ─────────────────────────────────────────────────

class DecisionPriorityItem(BaseModel):
    priority_id: str
    priority: str  # CRITICAL, HIGH, MEDIUM, LOW
    category: str  # SQUAD_GAP, RECRUITMENT, AUCTION_PURSE, DATA_CONFIDENCE, TACTICAL
    title: str
    explanation: str
    evidence: List[str] = Field(default_factory=list)
    affected_role: Optional[str] = None
    player_id: Optional[int] = None
    team_id: Optional[int] = None
    recommended_action: str
    confidence: float  # 0.0 to 100.0


class DecisionPriorityResponse(BaseModel):
    total_priorities: int
    critical_count: int
    high_count: int
    medium_count: int
    low_count: int
    priorities: List[DecisionPriorityItem] = Field(default_factory=list)


# ── Recommendation Aggregation Schemas ───────────────────────────────────────

class ExecutiveDecisionScoreBreakdown(BaseModel):
    squad_need: float          # 0 to 100
    player_quality: float      # 0 to 100
    squad_fit: float           # 0 to 100
    role_scarcity: float       # 0 to 100
    valuation_opportunity: float # 0 to 100
    budget_compatibility: float  # 0 to 100
    data_confidence: float     # 0 to 100
    overall_decision_score: float # 0 to 100
    weights_used: Dict[str, float] = Field(default_factory=dict)


class AggregatedRecommendationItem(BaseModel):
    player_id: int
    player_name: str
    primary_role: str
    recommendation: str  # TARGET, SCOUT, AVOID, RETAIN
    priority: str        # CRITICAL, HIGH, MEDIUM, LOW
    decision_score: float  # 0.0 to 100.0
    confidence: float      # 0.0 to 100.0
    data_trust_score: float
    data_trust_level: str  # HIGH, MEDIUM, LOW, UNTRUSTY
    has_low_trust_warning: bool = False
    reasons: List[str] = Field(default_factory=list)
    risks: List[str] = Field(default_factory=list)
    recommended_action: str
    estimated_valuation: Optional[float] = None
    max_sensible_bid: Optional[float] = None
    score_breakdown: Optional[ExecutiveDecisionScoreBreakdown] = None


class RecommendationAggregationResponse(BaseModel):
    total_recommendations: int
    top_targets_count: int
    low_confidence_warnings_count: int
    recommendations: List[AggregatedRecommendationItem] = Field(default_factory=list)


# ── Alert Schemas ─────────────────────────────────────────────────────────────

class FranchiseAlertItem(BaseModel):
    alert_id: str
    severity: str  # CRITICAL, WARNING, INFO
    category: str  # SQUAD, AUCTION, DATA_TRUST, PERFORMANCE
    title: str
    description: str
    evidence: List[str] = Field(default_factory=list)
    recommended_action: str
    confidence: float  # 0.0 to 100.0


class FranchiseAlertResponse(BaseModel):
    total_alerts: int
    critical_count: int
    warning_count: int
    info_count: int
    alerts: List[FranchiseAlertItem] = Field(default_factory=list)


# ── Data Confidence Schemas ───────────────────────────────────────────────────

class DataConfidenceOverviewResponse(BaseModel):
    overall_data_trust_score: float  # 0 to 100
    confidence_rating: str  # HIGH, MEDIUM, LOW, UNTRUSTY
    total_players_evaluated: int
    high_trust_count: int
    medium_trust_count: int
    low_trust_count: int
    untrusted_count: int
    warnings: List[str] = Field(default_factory=list)
    missing_data_indicators: Dict[str, int] = Field(default_factory=dict)


# ── Executive What-If Scenario Schemas ────────────────────────────────────────

class ExecutiveScenarioRequest(BaseModel):
    scenario_type: str  # ACQUIRE_PLAYER, LOSE_PLAYER, UNAVAILABLE_PLAYER, OVERPAY_ACQUISITION, UNDERPAY_ACQUISITION, BUDGET_REDUCTION, BUDGET_INCREASE
    team_id: int
    player_id: Optional[int] = None
    acquisition_price: Optional[float] = None
    budget_delta: Optional[float] = None


class ExecutiveScenarioResponse(BaseModel):
    scenario_type: str
    team_id: int
    player_id: Optional[int] = None
    player_name: Optional[str] = None
    before_squad_score: float
    after_squad_score: float
    score_delta: float
    newly_exposed_gaps: List[str] = Field(default_factory=list)
    resolved_gaps: List[str] = Field(default_factory=list)
    budget_impact: str
    tactical_impact: str
    executive_recommendation: str
    confidence: float


# ── Executive Summary Snapshot ────────────────────────────────────────────────

class ExecutiveSummaryResponse(BaseModel):
    generated_at: datetime
    team_id: int
    team_name: str
    overview: FranchiseOverviewResponse
    top_priorities: List[DecisionPriorityItem] = Field(default_factory=list)
    top_recommendations: List[AggregatedRecommendationItem] = Field(default_factory=list)
    critical_alerts: List[FranchiseAlertItem] = Field(default_factory=list)
    data_confidence: DataConfidenceOverviewResponse
    key_strengths: List[str] = Field(default_factory=list)
    key_weaknesses: List[str] = Field(default_factory=list)
    recommended_executive_actions: List[str] = Field(default_factory=list)
