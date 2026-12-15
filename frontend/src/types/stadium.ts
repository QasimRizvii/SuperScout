/**
 * SuperScout Frontend — AI Stadium Intelligence & Dynamic Field Placement Types
 * Strictly aligned with backend/app/schemas/stadium.py
 */

export interface StadiumHistoricalSummary {
  matches_recorded: number;
  avg_first_innings_score: number | null;
  avg_second_innings_score: number | null;
  chase_win_pct: number | null;
  highest_team_total: number | null;
  lowest_team_total: number | null;
  powerplay_avg_runs: number | null;
  pace_economy: number | null;
  spin_economy: number | null;
  pace_wicket_share_pct: number | null;
  spin_wicket_share_pct: number | null;
  data_source_label: string;
}

export interface StadiumProfile {
  id: number;
  code: string;
  name: string;
  short_name: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
  timezone: string;
  capacity: number | null;
  pitch_orientation_deg: number;
  north_end_name: string | null;
  south_end_name: string | null;
  boundary_straight_m: number | null;
  boundary_square_off_m: number | null;
  boundary_square_leg_m: number | null;
  boundary_fine_leg_m: number | null;
  boundary_third_man_m: number | null;
  dimensions_verified: boolean;
  boundary_notes: string | null;
  pitch_surface_type: string | null;
  pitch_slope_notes: string | null;
  default_pace_rating: number | null;
  default_spin_rating: number | null;
  default_bounce_rating: number | null;
  default_seam_rating: number | null;
  metadata_source: string | null;
  model_variant: string;
  is_active: boolean;
  venue_id: number | null;
  historical_summary: StadiumHistoricalSummary | null;
  created_at: string;
  updated_at: string;
}

export interface StadiumCreatePayload {
  code: string;
  name: string;
  short_name: string;
  city: string;
  country: string;
  latitude: number;
  longitude: number;
  timezone?: string;
  capacity?: number | null;
  pitch_orientation_deg?: number;
  north_end_name?: string | null;
  south_end_name?: string | null;
  boundary_straight_m?: number | null;
  boundary_square_off_m?: number | null;
  boundary_square_leg_m?: number | null;
  boundary_fine_leg_m?: number | null;
  boundary_third_man_m?: number | null;
  dimensions_verified?: boolean;
  boundary_notes?: string | null;
  pitch_surface_type?: string | null;
  pitch_slope_notes?: string | null;
  default_pace_rating?: number | null;
  default_spin_rating?: number | null;
  default_bounce_rating?: number | null;
  default_seam_rating?: number | null;
  metadata_source?: string | null;
  model_variant?: string;
}

export interface HourlyForecastPoint {
  time_iso: string;
  temperature_c: number | null;
  humidity_pct: number | null;
  rain_probability_pct: number | null;
  precipitation_mm: number | null;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  cloud_cover_pct: number | null;
  visibility_km: number | null;
  condition: string;
}

export interface WeatherIntelligence {
  stadium_id: number;
  stadium_name: string;
  provider_name: string;
  status: "live" | "unavailable";
  error_message: string | null;
  fetched_at: string;
  timezone: string;
  temperature_c: number | null;
  feels_like_c: number | null;
  humidity_pct: number | null;
  pressure_hpa: number | null;
  cloud_cover_pct: number | null;
  rain_probability_pct: number | null;
  rainfall_mm: number | null;
  visibility_km: number | null;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  condition: string;
  hourly_forecast: HourlyForecastPoint[];
  match_window_summary: string | null;
}

export interface WindEffectItem {
  factor: string;
  assessment: string;
  impact_level: string;
  explanation: string;
}

export interface WindAnalysisRequest {
  stadium_id: number;
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  humidity_pct: number | null;
  cloud_cover_pct?: number | null;
  bowling_end: "north" | "south";
  bowler_type: string;
  delivery_type: string;
}

export interface WindAnalysisResponse {
  stadium_id: number;
  pitch_orientation_deg: number;
  bowling_end: "north" | "south";
  wind_speed_kmh: number | null;
  wind_direction_deg: number | null;
  compass_cardinal: string;
  relative_angle_deg: number | null;
  headwind_kmh: number | null;
  tailwind_kmh: number | null;
  crosswind_kmh: number | null;
  crosswind_side: string;
  preferred_end_hint: string;
  contextual_disclaimer: string;
  effects: WindEffectItem[];
}

export interface PitchConditionResponse {
  stadium_id: number;
  stadium_name: string;
  format: string;
  primary_label: string;
  verified_surface_type: string | null;
  verified_historical_stats: StadiumHistoricalSummary;
  assessed_characteristics: Record<string, number | null>;
  format_notes: string;
  deterioration_outlook: string;
  data_separation_note: string;
}

export interface PhaseStatSplit {
  phase: string;
  balls: number;
  runs: number;
  dismissals: number;
  strike_rate: number;
  dot_pct: number;
  boundary_pct: number;
  economy: number | null;
}

export interface ScoringZoneEstimate {
  zone: string;
  angle_center_deg: number;
  tendency_score: number;
  is_boundary_zone: boolean;
  basis: string;
}

export interface BatsmanIntelResponse {
  player_id: number;
  player_name: string;
  photo_url: string | null;
  role: string;
  batting_hand: string | null;
  batting_style: string | null;
  inferred_batting_position: number | null;
  sample_matches: number;
  sample_balls: number;
  runs: number;
  average: number | null;
  strike_rate: number;
  boundary_pct: number;
  dot_ball_pct: number;
  rotation_pct: number;
  dismissals: number;
  dismissal_breakdown: Record<string, number>;
  recent_form_runs: number[];
  phase_splits: PhaseStatSplit[];
  vs_pace: PhaseStatSplit | null;
  vs_spin: PhaseStatSplit | null;
  estimated_zones: ScoringZoneEstimate[];
  data_availability_note: string;
}

export interface BowlerIntelResponse {
  player_id: number;
  player_name: string;
  photo_url: string | null;
  role: string;
  bowling_style: string | null;
  bowling_arm: string | null;
  sample_matches: number;
  balls_bowled: number;
  overs_bowled: number;
  runs_conceded: number;
  wickets: number;
  economy: number;
  bowling_average: number | null;
  bowling_strike_rate: number | null;
  dot_ball_pct: number;
  boundary_conceded_pct: number;
  wides: number;
  no_balls: number;
  recent_form_wickets: number[];
  phase_splits: PhaseStatSplit[];
  head_to_head_vs_batter: Record<string, unknown> | null;
  recommended_deliveries: Array<Record<string, string>>;
  data_availability_note: string;
}

export interface OpponentWeaknessItem {
  category: string;
  title: string;
  weakness_score_pct: number | null;
  sample_balls: number;
  runs: number;
  dismissals: number;
  strike_rate: number;
  dot_pct: number;
  boundary_pct: number;
  historical_period: string | null;
  confidence: string;
  recommendation: string;
  methodology: string;
}

export interface OpponentWeaknessResponse {
  batter_id: number;
  batter_name: string;
  bowler_id: number | null;
  vulnerabilities: OpponentWeaknessItem[];
  evidence_summary: string;
}

export interface FielderMarker {
  id: string;
  name: string;
  position: string;
  x: number;
  z: number;
  zone: string;
  distance_m: number;
  purpose: string;
  shot_restricted: string | null;
  zone_protected: string | null;
  risk_introduced: string | null;
  tactical_advantage: string | null;
  is_valid: boolean;
  violation_reason: string | null;
}

export interface CompetitionRule {
  id: number;
  code: string;
  name: string;
  format: string;
  phase: string;
  over_start: number;
  over_end: number | null;
  max_outside_circle: number | null;
  min_inside_circle: number | null;
  max_behind_square_leg: number;
  max_behind_square_off: number | null;
  circle_radius_yards: number;
  rule_scope: string;
  law_reference: string | null;
  notes: string | null;
  is_active: boolean;
}

export interface FieldValidationViolation {
  code: string;
  severity: "critical" | "warning" | string;
  scope: string;
  message: string;
  affected_fielder_ids: string[];
  suggested_fix: string;
}

export interface FieldValidationResponse {
  is_legal: boolean;
  rule_applied: CompetitionRule;
  total_fielders: number;
  inside_circle_count: number;
  outside_circle_count: number;
  behind_square_leg_count: number;
  violations: FieldValidationViolation[];
  corrected_fielders: FielderMarker[] | null;
}

export interface OverPlanItem {
  ball_number: number;
  line: string;
  length: string;
  delivery_type: string;
  target_zone: string;
  reasoning: string;
  confidence: string;
}

export interface BowlingStrategyResponse {
  recommended_end: string;
  primary_line: string;
  primary_length: string;
  primary_delivery: string;
  variations: string[];
  change_of_bowler_advice: string | null;
  over_plan: OverPlanItem[];
  overall_confidence: string;
  reasoning_summary: string;
}

export type StrategyMode =
  | "aggressive"
  | "defensive"
  | "balanced"
  | "boundary_protection"
  | "wicket_taking"
  | "custom";

export interface FieldRecommendationRequest {
  stadium_id: number;
  format: string;
  innings_number: number;
  striker_id?: number | null;
  non_striker_id?: number | null;
  bowler_id?: number | null;
  batter_hand: "RHB" | "LHB";
  bowler_style: string;
  bowling_end: "north" | "south";
  over_number: number;
  current_score: number;
  wickets_lost: number;
  target_score?: number | null;
  strategy_mode: StrategyMode;
  rule_code?: string | null;
  wind_speed_kmh?: number | null;
  wind_direction_deg?: number | null;
  recent_balls?: Array<Record<string, unknown>>;
}

export interface FieldRecommendationResponse {
  stadium_id: number;
  stadium_name: string;
  format: string;
  strategy_mode: string;
  bowling_end: "north" | "south";
  batter_hand: "RHB" | "LHB";
  required_run_rate: number | null;
  fielders: FielderMarker[];
  validation: FieldValidationResponse;
  bowling_strategy: BowlingStrategyResponse;
  wind_summary: WindAnalysisResponse;
  tactical_summary: string;
  confidence_score: number;
}

export interface FieldConfigSaveRequest {
  name: string;
  stadium_id: number;
  format: string;
  strategy_mode: string;
  rule_code: string;
  batter_id?: number | null;
  bowler_id?: number | null;
  bowling_end: "north" | "south";
  innings_number: number;
  over_number: number;
  current_score: number;
  wickets_lost: number;
  target_score?: number | null;
  fielders: FielderMarker[];
  tactical_summary?: string | null;
}

export interface FieldConfigSaved {
  id: number;
  name: string;
  stadium_id: number;
  format: string;
  strategy_mode: string;
  rule_code: string;
  batter_id: number | null;
  bowler_id: number | null;
  bowling_end: string;
  innings_number: number;
  over_number: number;
  current_score: number;
  wickets_lost: number;
  target_score: number | null;
  fielders: FielderMarker[];
  is_legal: boolean;
  validation_summary: Record<string, unknown> | null;
  tactical_summary: string | null;
  created_by_user_id: number | null;
  created_at: string;
}

export interface PlatformConfig {
  key: string;
  weather_provider: "open_meteo" | "openweathermap" | string;
  cricket_data_provider: "cricsheet_postgres" | "cricapi" | string;
  live_match_provider: "manual" | "cricapi" | string;
  ai_explanation_mode: "statistical_tactical" | "strict_historical" | string;
  weather_api_key_configured: boolean;
  cricket_api_key_configured: boolean;
  updated_at: string | null;
}

export interface PlayerOptionItem {
  id: number;
  name: string;
  short_name?: string | null;
  role: string;
  batting_style?: string | null;
  bowling_style?: string | null;
  nationality?: string | null;
  profile_image_url?: string | null;
}

