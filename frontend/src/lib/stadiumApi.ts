/**
 * SuperScout Frontend — AI Stadium Intelligence & Dynamic Field Placement API Client
 */
import {
  getAccessToken,
  notifyUnauthorized,
  refreshAccessToken,
} from "@/lib/authSession";
import type {
  BatsmanIntelResponse,
  BowlerIntelResponse,
  CompetitionRule,
  FieldConfigSaved,
  FieldConfigSaveRequest,
  FielderMarker,
  FieldRecommendationRequest,
  FieldRecommendationResponse,
  FieldValidationResponse,
  OpponentWeaknessResponse,
  PitchConditionResponse,
  PlatformConfig,
  PlayerOptionItem,
  StadiumCreatePayload,
  StadiumProfile,
  WeatherIntelligence,
  WindAnalysisRequest,
  WindAnalysisResponse,
} from "@/types/stadium";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const DEFAULT_TIMEOUT_MS = 30_000;

async function stadiumFetch<T>(
  endpoint: string,
  options: RequestInit = {},
  _authRetried = false
): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), DEFAULT_TIMEOUT_MS);

  const token = getAccessToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  try {
    const res = await fetch(url, {
      ...options,
      credentials: "include",
      headers,
      signal: controller.signal,
    });
    clearTimeout(timeoutId);

    if (res.status === 401 && !_authRetried) {
      const refreshed = await refreshAccessToken();
      if (refreshed?.access_token) {
        return stadiumFetch<T>(endpoint, options, true);
      }
      notifyUnauthorized();
    }

    if (!res.ok) {
      let detail = `HTTP ${res.status}: ${res.statusText}`;
      try {
        const body = await res.json();
        if (typeof body?.detail === "string") detail = body.detail;
        else if (typeof body?.detail?.message === "string") detail = body.detail.message;
        else if (body?.message) detail = String(body.message);
      } catch {
        // leave default HTTP detail
      }
      throw new Error(detail);
    }

    if (res.status === 204) {
      return undefined as T;
    }
    return (await res.json()) as T;
  } catch (err) {
    clearTimeout(timeoutId);
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(`Request to ${endpoint} timed out.`);
    }
    throw err;
  }
}

export const stadiumApi = {
  listStadiums: (includeHistory = true): Promise<StadiumProfile[]> =>
    stadiumFetch<StadiumProfile[]>(
      `/api/v1/stadium-analytics/stadiums?include_history=${includeHistory}`
    ),

  getStadium: (stadiumId: number): Promise<StadiumProfile> =>
    stadiumFetch<StadiumProfile>(`/api/v1/stadium-analytics/stadiums/${stadiumId}`),

  getWeather: (
    stadiumId: number,
    options?: { provider?: string; forceRefresh?: boolean }
  ): Promise<WeatherIntelligence> => {
    const params = new URLSearchParams();
    if (options?.provider) params.set("provider", options.provider);
    if (options?.forceRefresh) params.set("force_refresh", "true");
    const q = params.toString() ? `?${params.toString()}` : "";
    return stadiumFetch<WeatherIntelligence>(
      `/api/v1/stadium-analytics/stadiums/${stadiumId}/weather${q}`
    );
  },

  getPitchAnalysis: (
    stadiumId: number,
    format = "T20"
  ): Promise<PitchConditionResponse> =>
    stadiumFetch<PitchConditionResponse>(
      `/api/v1/stadium-analytics/stadiums/${stadiumId}/pitch-analysis?format=${encodeURIComponent(
        format
      )}`
    ),

  analyzeWind: (payload: WindAnalysisRequest): Promise<WindAnalysisResponse> =>
    stadiumFetch<WindAnalysisResponse>("/api/v1/stadium-analytics/wind-analysis", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getBatsmanIntel: (
    playerId: number,
    format?: string
  ): Promise<BatsmanIntelResponse> => {
    const q = format ? `?format=${encodeURIComponent(format)}` : "";
    return stadiumFetch<BatsmanIntelResponse>(
      `/api/v1/stadium-analytics/batsman/${playerId}${q}`
    );
  },

  getBowlerIntel: (
    playerId: number,
    batterId?: number | null
  ): Promise<BowlerIntelResponse> => {
    const q = batterId ? `?batter_id=${batterId}` : "";
    return stadiumFetch<BowlerIntelResponse>(
      `/api/v1/stadium-analytics/bowler/${playerId}${q}`
    );
  },

  getOpponentWeakness: (
    batterId: number,
    bowlerId?: number | null
  ): Promise<OpponentWeaknessResponse> => {
    const q = bowlerId ? `?bowler_id=${bowlerId}` : "";
    return stadiumFetch<OpponentWeaknessResponse>(
      `/api/v1/stadium-analytics/opponent-weakness/${batterId}${q}`
    );
  },

  listRules: (format?: string): Promise<CompetitionRule[]> => {
    const q = format ? `?format=${encodeURIComponent(format)}` : "";
    return stadiumFetch<CompetitionRule[]>(`/api/v1/stadium-analytics/rules${q}`);
  },

  validateField: (payload: {
    stadium_id: number;
    format: string;
    over_number: number;
    rule_code?: string | null;
    bowling_end: "north" | "south";
    batter_hand: "RHB" | "LHB";
    fielders: FielderMarker[];
  }): Promise<FieldValidationResponse> => {
    const { batter_hand, ...body } = payload;
    return stadiumFetch<FieldValidationResponse>(
      `/api/v1/stadium-analytics/validate-field?batter_hand=${encodeURIComponent(
        batter_hand
      )}`,
      {
        method: "POST",
        body: JSON.stringify(body),
      }
    );
  },

  recommendField: (
    payload: FieldRecommendationRequest
  ): Promise<FieldRecommendationResponse> =>
    stadiumFetch<FieldRecommendationResponse>(
      "/api/v1/stadium-analytics/recommend-field",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  listSavedConfigs: (stadiumId?: number): Promise<FieldConfigSaved[]> => {
    const q = stadiumId ? `?stadium_id=${stadiumId}` : "";
    return stadiumFetch<FieldConfigSaved[]>(
      `/api/v1/stadium-analytics/field-configs${q}`
    );
  },

  saveFieldConfig: (
    payload: FieldConfigSaveRequest,
    batterHand: "RHB" | "LHB"
  ): Promise<FieldConfigSaved> =>
    stadiumFetch<FieldConfigSaved>(
      `/api/v1/stadium-analytics/field-configs?batter_hand=${encodeURIComponent(
        batterHand
      )}`,
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),

  deleteSavedConfig: (configId: number): Promise<void> =>
    stadiumFetch<void>(`/api/v1/stadium-analytics/field-configs/${configId}`, {
      method: "DELETE",
    }),

  searchPlayers: async (search = "", limit = 25): Promise<PlayerOptionItem[]> => {
    const q = new URLSearchParams({
      page: "1",
      limit: String(limit),
    });
    if (search.trim()) q.set("search", search.trim());
    const data = await stadiumFetch<{ items?: PlayerOptionItem[] } | PlayerOptionItem[]>(
      `/api/v1/players?${q.toString()}`
    );
    return Array.isArray(data) ? data : data.items ?? [];
  },

  // Admin Operations
  adminCreateStadium: (payload: StadiumCreatePayload): Promise<StadiumProfile> =>
    stadiumFetch<StadiumProfile>("/api/v1/stadium-analytics/admin/stadiums", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  adminUpdateStadium: (
    stadiumId: number,
    payload: Partial<StadiumCreatePayload>
  ): Promise<StadiumProfile> =>
    stadiumFetch<StadiumProfile>(
      `/api/v1/stadium-analytics/admin/stadiums/${stadiumId}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    ),

  adminUpdateRule: (
    ruleCode: string,
    payload: {
      max_outside_circle?: number | null;
      min_inside_circle?: number | null;
      max_behind_square_leg?: number;
      notes?: string | null;
      is_active?: boolean;
    }
  ): Promise<CompetitionRule> =>
    stadiumFetch<CompetitionRule>(
      `/api/v1/stadium-analytics/admin/rules/${encodeURIComponent(ruleCode)}`,
      {
        method: "PATCH",
        body: JSON.stringify(payload),
      }
    ),

  adminGetSettings: (): Promise<PlatformConfig> =>
    stadiumFetch<PlatformConfig>("/api/v1/stadium-analytics/admin/settings"),

  adminUpdateSettings: (
    payload: Partial<Omit<PlatformConfig, "key" | "weather_api_key_configured" | "cricket_api_key_configured" | "updated_at">>
  ): Promise<PlatformConfig> =>
    stadiumFetch<PlatformConfig>("/api/v1/stadium-analytics/admin/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
};

