/**
 * SuperScout Frontend — Phase 1 Data Centre & Historical Foundation Types
 */

export interface EntityCountSummary {
  competitions: number;
  seasons: number;
  franchises: number;
  teams: number;
  venues: number;
  players: number;
  players_with_cricsheet_id: number;
  matches: number;
  innings: number;
  deliveries: number;
  batting_performances: number;
  bowling_performances: number;
  fielding_performances: number;
  squad_memberships: number;
  player_role_history: number;
  player_matchups: number;
}

export interface DataImportRunItem {
  id?: number | null;
  source_id: number;
  batch_id: string;
  dataset_version?: string | null;
  raw_archive_path?: string | null;
  raw_checksum?: string | null;
  status: string;
  files_total: number;
  matches_processed: number;
  matches_inserted: number;
  matches_skipped: number;
  deliveries_inserted: number;
  records_failed: number;
  warnings_count: number;
  triggered_by: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface DataCentreOverview {
  dataset_scope: string;
  counts: EntityCountSummary;
  earliest_match_date?: string | null;
  latest_match_date?: string | null;
  health_score: number;
  health_grade: string;
  core_completeness_pct: number;
  consistency_issues_count: number;
  duplicate_players_count: number;
  duplicate_matches_count: number;
  integrity_issues_count: number;
  anomalies_count: number;
  sources_count: number;
  last_import_run?: DataImportRunItem | null;
}

export interface DataSourceItem {
  id: number;
  code: string;
  name: string;
  source_type: string;
  url?: string | null;
  license_name: string;
  license_url?: string | null;
  attribution_text?: string | null;
  description?: string | null;
  is_active: boolean;
  created_at: string;
}

export interface SeasonCoverageItem {
  season: string;
  competition: string;
  start_date?: string | null;
  end_date?: string | null;
  matches: number;
  innings: number;
  deliveries: number;
  teams_active: number;
  batting_performances: number;
  bowling_performances: number;
}

export interface RuleIssueBreakdownItem {
  rule_code: string;
  entity: string;
  severity: string;
  count: number;
  sample_description: string;
}

export interface ValidationCompletenessItem {
  entity_name: string;
  total_records: number;
  complete_records: number;
  completeness_percentage: number;
  missing_fields: string[];
}

export interface DuplicatePlayerSampleItem {
  player1_id: number;
  player1_name: string;
  player2_id: number;
  player2_name: string;
  similarity_score: number;
  matching_fields: string[];
  recommendation: string;
}

export interface ValidationSummaryResponse {
  health_score: number;
  health_grade: string;
  summary: Record<string, unknown>;
  completeness: ValidationCompletenessItem[];
  rule_breakdown: RuleIssueBreakdownItem[];
  duplicate_players_sample: DuplicatePlayerSampleItem[];
  duplicate_matches_count: number;
  integrity_issues_count: number;
  anomalies_count: number;
  recommendations: string[];
}

export interface FranchiseItem {
  id: number;
  canonical_name: string;
  short_name: string;
  city?: string | null;
  country: string;
  founded_year?: number | null;
  is_active: boolean;
  teams_count: number;
  total_matches: number;
  total_wins: number;
}

export interface PaginatedResult<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

