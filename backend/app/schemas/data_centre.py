"""
SuperScout Backend — Phase 1 Data Centre Pydantic Schemas
"""
from datetime import date, datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class DataSourceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    source_type: str
    url: Optional[str] = None
    license_name: str
    license_url: Optional[str] = None
    attribution_text: Optional[str] = None
    description: Optional[str] = None
    is_active: bool
    created_at: datetime


class DataImportRunItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: Optional[int] = None
    source_id: int
    batch_id: str
    dataset_version: Optional[str] = None
    raw_archive_path: Optional[str] = None
    raw_checksum: Optional[str] = None
    status: str
    files_total: int
    matches_processed: int
    matches_inserted: int
    matches_skipped: int
    deliveries_inserted: int
    records_failed: int
    warnings_count: int
    triggered_by: str
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None


class SeasonCoverageItem(BaseModel):
    season: str
    competition: str
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    matches: int
    innings: int
    deliveries: int
    teams_active: int
    batting_performances: int
    bowling_performances: int


class EntityCountSummary(BaseModel):
    competitions: int
    seasons: int
    franchises: int
    teams: int
    venues: int
    players: int
    players_with_cricsheet_id: int
    matches: int
    innings: int
    deliveries: int
    batting_performances: int
    bowling_performances: int
    fielding_performances: int
    squad_memberships: int
    player_role_history: int
    player_matchups: int


class DataCentreOverviewResponse(BaseModel):
    dataset_scope: str
    counts: EntityCountSummary
    earliest_match_date: Optional[date] = None
    latest_match_date: Optional[date] = None
    health_score: float
    health_grade: str
    core_completeness_pct: float
    consistency_issues_count: int
    duplicate_players_count: int
    duplicate_matches_count: int
    integrity_issues_count: int
    anomalies_count: int
    sources_count: int
    last_import_run: Optional[DataImportRunItem] = None


class RuleIssueBreakdownItem(BaseModel):
    rule_code: str
    entity: str
    severity: str
    count: int
    sample_description: str


class ValidationCompletenessItem(BaseModel):
    entity_name: str
    total_records: int
    complete_records: int
    completeness_percentage: float
    missing_fields: List[str] = Field(default_factory=list)


class ValidationSummaryResponse(BaseModel):
    health_score: float
    health_grade: str
    summary: Dict[str, Any] = Field(default_factory=dict)
    completeness: List[ValidationCompletenessItem] = Field(default_factory=list)
    rule_breakdown: List[RuleIssueBreakdownItem] = Field(default_factory=list)
    duplicate_players_sample: List[Dict[str, Any]] = Field(default_factory=list)
    duplicate_matches_count: int = 0
    integrity_issues_count: int = 0
    anomalies_count: int = 0
    recommendations: List[str] = Field(default_factory=list)


class CricsheetImportTriggerRequest(BaseModel):
    confirm_admin_action: bool = Field(
        ...,
        description="Explicit admin confirmation flag required to trigger historical ingestion",
    )
    dry_run: bool = Field(True, description="Simulate import without writing changes when True")
    limit: Optional[int] = Field(None, ge=1, le=2000, description="Optional cap on match JSON files")
    triggered_by: str = Field("admin_data_centre", max_length=100)

