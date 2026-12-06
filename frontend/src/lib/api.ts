/**
 * SuperScout Frontend — API Client
 *
 * Centralised fetch wrapper that all frontend modules use to communicate
 * with the FastAPI backend.
 */
import {
  getAccessToken,
  notifyUnauthorized,
  refreshAccessToken,
} from "@/lib/authSession";
import type {
  ApiError,
  HealthResponse,
  PaginatedResponse,
  Player,
  Team,
  Venue,
  Match,
  Auction,
} from "@/types/api";

// ── Base URL ──────────────────────────────────────────────────────────────────
const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

// ── Generic Fetch Wrapper ─────────────────────────────────────────────────────

interface FetchOptions extends RequestInit {
  timeoutMs?: number;
  retries?: number;
}

const DEFAULT_TIMEOUT_MS = 30_000;
const COLD_START_RETRY_DELAY_MS = 1_500;
const TRANSIENT_GATEWAY_STATUSES = new Set([502, 503, 504]);

function waitMs(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

/**
 * Fetch a JSON response from the API.
 *
 * Uses a 30s default timeout to accommodate Render free-tier cold starts and
 * performs a single retry for idempotent GET requests on transient gateway/network failures.
 *
 * @throws {ApiError} if the request fails or the server returns a non-2xx status.
 */
async function apiFetch<T>(
  path: string,
  options: FetchOptions = {},
  allowAuthRetry: boolean = true
): Promise<T> {
  const method = (options.method ?? "GET").toUpperCase();
  const isIdempotentGet = method === "GET" || method === "HEAD";
  const {
    timeoutMs = DEFAULT_TIMEOUT_MS,
    retries = isIdempotentGet ? 1 : 0,
    ...fetchOptions
  } = options;

  let lastError: ApiError | null = null;

  for (let attempt = 0; attempt <= retries; attempt++) {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);
    const token = getAccessToken();

    try {
      const response = await fetch(`${API_BASE_URL}${path}`, {
        ...fetchOptions,
        credentials: "include",
        method,
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...fetchOptions.headers,
        },
      });

      if (response.status === 401 && allowAuthRetry) {
        clearTimeout(timeoutId);
        const refreshed = await refreshAccessToken();
        if (refreshed) {
          return apiFetch<T>(path, options, false);
        }
        notifyUnauthorized();
      }

      if (!response.ok) {
        let errorDetail = `HTTP ${response.status}: ${response.statusText}`;
        try {
          const errorBody = await response.json();
          errorDetail = errorBody.detail ?? errorDetail;
        } catch {
          // Response body wasn't valid JSON — use the status text
        }

        const apiErr: ApiError = {
          detail: errorDetail,
          status_code: response.status,
        };

        if (
          attempt < retries &&
          TRANSIENT_GATEWAY_STATUSES.has(response.status)
        ) {
          lastError = apiErr;
          await waitMs(COLD_START_RETRY_DELAY_MS);
          continue;
        }

        throw apiErr;
      }

      if (response.status === 204) {
        return undefined as T;
      }

      return (await response.json()) as T;
    } catch (err) {
      let wrapped: ApiError;
      if ((err as Error).name === "AbortError") {
        wrapped = {
          detail: "Request timed out. The API server may be waking up or unavailable.",
        };
      } else if ((err as ApiError).detail) {
        // Structured HTTP error (4xx/500) — do not retry real application errors unless gateway 502/503/504
        const apiErr = err as ApiError;
        if (
          apiErr.status_code &&
          !TRANSIENT_GATEWAY_STATUSES.has(apiErr.status_code)
        ) {
          throw apiErr;
        }
        wrapped = apiErr;
      } else {
        wrapped = {
          detail: "Unable to connect to the SuperScout API.",
        };
      }

      lastError = wrapped;
      if (attempt < retries) {
        await waitMs(COLD_START_RETRY_DELAY_MS);
        continue;
      }
      throw wrapped;
    } finally {
      clearTimeout(timeoutId);
    }
  }

  throw lastError ?? ({ detail: "Unable to connect to the SuperScout API." } as ApiError);
}

// ── Health API ────────────────────────────────────────────────────────────────

export async function checkHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/api/v1/health");
}

// ── Phase 2 Cricket Data API Functions ────────────────────────────────────────

export async function getPlayers(
  params: { page?: number; page_size?: number; name?: string; role?: string } = {}
): Promise<PaginatedResponse<Player>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", params.page.toString());
  if (params.page_size) query.set("page_size", params.page_size.toString());
  if (params.name) query.set("name", params.name);
  if (params.role) query.set("role", params.role);
  const path = `/api/v1/players${query.toString() ? `?${query.toString()}` : ""}`;
  return apiFetch<PaginatedResponse<Player>>(path);
}

export async function getTeams(
  params: { page?: number; page_size?: number; name?: string } = {}
): Promise<PaginatedResponse<Team>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", params.page.toString());
  if (params.page_size) query.set("page_size", params.page_size.toString());
  if (params.name) query.set("name", params.name);
  const path = `/api/v1/teams${query.toString() ? `?${query.toString()}` : ""}`;
  return apiFetch<PaginatedResponse<Team>>(path);
}

export async function getVenues(
  params: { page?: number; page_size?: number; city?: string } = {}
): Promise<PaginatedResponse<Venue>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", params.page.toString());
  if (params.page_size) query.set("page_size", params.page_size.toString());
  if (params.city) query.set("city", params.city);
  const path = `/api/v1/venues${query.toString() ? `?${query.toString()}` : ""}`;
  return apiFetch<PaginatedResponse<Venue>>(path);
}

export async function getMatches(
  params: { page?: number; page_size?: number; season?: string } = {}
): Promise<PaginatedResponse<Match>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", params.page.toString());
  if (params.page_size) query.set("page_size", params.page_size.toString());
  if (params.season) query.set("season", params.season);
  const path = `/api/v1/matches${query.toString() ? `?${query.toString()}` : ""}`;
  return apiFetch<PaginatedResponse<Match>>(path);
}

export async function getAuctions(
  params: { page?: number; page_size?: number; season?: string } = {}
): Promise<PaginatedResponse<Auction>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", params.page.toString());
  if (params.page_size) query.set("page_size", params.page_size.toString());
  if (params.season) query.set("season", params.season);
  const path = `/api/v1/auctions${query.toString() ? `?${query.toString()}` : ""}`;
  return apiFetch<PaginatedResponse<Auction>>(path);
}

// Export base URL
export { API_BASE_URL };
