/**
 * SuperScout Frontend — Phase 1 Data Centre API Client (with Phase 2 Auth Support)
 */
import {
  getAccessToken,
  notifyUnauthorized,
  refreshAccessToken,
} from "@/lib/authSession";
import type {
  DataCentreOverview,
  DataImportRunItem,
  DataSourceItem,
  FranchiseItem,
  PaginatedResult,
  SeasonCoverageItem,
  ValidationSummaryResponse,
} from "@/types/dataCentre";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

const DEFAULT_TIMEOUT_MS = 30_000;
const TRANSIENT_STATUSES = new Set([502, 503, 504]);

async function dcFetch<T>(
  path: string,
  options: RequestInit & { timeoutMs?: number } = {},
  allowAuthRetry = true
): Promise<T> {
  const { timeoutMs = DEFAULT_TIMEOUT_MS, headers = {}, ...rest } = options;
  const method = (rest.method ?? "GET").toUpperCase();
  const maxAttempts = method === "GET" ? 2 : 1;

  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    const token = getAccessToken();

    try {
      const response = await fetch(`${API_BASE_URL}${path}`, {
        ...rest,
        credentials: "include",
        signal: controller.signal,
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...headers,
        },
      });
      clearTimeout(timer);

      if (response.status === 401 && allowAuthRetry) {
        const refreshed = await refreshAccessToken();
        if (refreshed) {
          return dcFetch<T>(path, options, false);
        }
        notifyUnauthorized();
      }

      if (!response.ok) {
        if (attempt < maxAttempts && TRANSIENT_STATUSES.has(response.status)) {
          await new Promise((r) => setTimeout(r, 1_500));
          continue;
        }
        let message = `API Error ${response.status}: ${response.statusText}`;
        try {
          const payload = await response.json();
          if (payload?.detail) message = String(payload.detail);
        } catch {
          // ignore non-json body
        }
        throw new Error(message);
      }

      return (await response.json()) as T;
    } catch (err) {
      clearTimeout(timer);
      const isAbort = err instanceof Error && err.name === "AbortError";
      if (attempt < maxAttempts && !isAbort) {
        await new Promise((r) => setTimeout(r, 1_500));
        continue;
      }
      if (isAbort) {
        throw new Error(
          `Request timed out after ${Math.round(timeoutMs / 1000)}s while contacting ${API_BASE_URL}`
        );
      }
      throw err instanceof Error ? err : new Error("Unexpected Data Centre API error");
    }
  }

  throw new Error("Unreachable");
}

export async function getDataCentreOverview(): Promise<DataCentreOverview> {
  return dcFetch<DataCentreOverview>("/api/v1/data-centre/overview");
}

export async function getDataSources(): Promise<DataSourceItem[]> {
  return dcFetch<DataSourceItem[]>("/api/v1/data-centre/sources");
}

export async function getSeasonCoverage(): Promise<SeasonCoverageItem[]> {
  return dcFetch<SeasonCoverageItem[]>("/api/v1/data-centre/coverage");
}

export async function getImportRuns(
  page = 1,
  pageSize = 20
): Promise<PaginatedResult<DataImportRunItem>> {
  return dcFetch<PaginatedResult<DataImportRunItem>>(
    `/api/v1/data-centre/imports?page=${page}&page_size=${pageSize}`
  );
}

export async function getValidationSummary(): Promise<ValidationSummaryResponse> {
  return dcFetch<ValidationSummaryResponse>(
    "/api/v1/data-centre/validation-summary"
  );
}

export async function getFranchises(): Promise<PaginatedResult<FranchiseItem>> {
  return dcFetch<PaginatedResult<FranchiseItem>>(
    "/api/v1/franchises?page=1&page_size=50&sort_by=wins&sort_dir=desc"
  );
}

export async function triggerCricsheetImport(params: {
  confirmAdminAction: boolean;
  dryRun: boolean;
  limit?: number;
}): Promise<DataImportRunItem> {
  return dcFetch<DataImportRunItem>("/api/v1/data-centre/imports/cricsheet", {
    method: "POST",
    timeoutMs: 120_000,
    body: JSON.stringify({
      confirm_admin_action: params.confirmAdminAction,
      dry_run: params.dryRun,
      limit: params.limit ?? null,
      triggered_by: "admin_data_centre_ui",
    }),
  });
}

