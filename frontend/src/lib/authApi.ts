/**
 * SuperScout Frontend — Authentication & Admin API Client
 */
import {
  clearAuthTokens,
  getAccessToken,
  getCsrfToken,
  notifyUnauthorized,
  refreshAccessToken,
  setAuthTokens,
} from "@/lib/authSession";
import type {
  AuditLogItem,
  AuthTokenResponse,
  AuthUser,
  PaginatedAuthResult,
  UserRole,
} from "@/types/auth";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function authFetch<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const token = getAccessToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((options.headers as Record<string, string>) ?? {}),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const controller = new AbortController();
  const timeoutId = setTimeout(() => controller.abort(), 30_000);
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...options,
      credentials: "include",
      headers,
      signal: controller.signal,
    });
  } catch (err) {
    clearTimeout(timeoutId);
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new Error(
        `Backend request to ${API_BASE_URL} timed out (Render free-tier instances may need ~30s to wake up). Please retry.`
      );
    }
    throw new Error(
      `Cannot connect to SuperScout backend (${API_BASE_URL}). Verify the backend service is running, NEXT_PUBLIC_API_URL is set on Vercel, and ALLOWED_ORIGINS includes this frontend URL.`
    );
  } finally {
    clearTimeout(timeoutId);
  }

  if (response.status === 401 && retryOn401) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      return authFetch<T>(path, options, false);
    }
    notifyUnauthorized();
  }

  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (errBody?.detail) {
        message =
          typeof errBody.detail === "string"
            ? errBody.detail
            : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore non-JSON body
    }
    throw new Error(message);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export interface BootstrapStatus {
  needs_initial_admin: boolean;
  bootstrap_secret_configured: boolean;
  public_registration_enabled: boolean;
}

export async function getBootstrapStatus(): Promise<BootstrapStatus> {
  return authFetch<BootstrapStatus>("/api/v1/auth/bootstrap-status", { method: "GET" }, false);
}

export async function bootstrapInitialAdmin(params: {
  bootstrap_secret: string;
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
}): Promise<AuthUser> {
  return authFetch<AuthUser>(
    "/api/v1/auth/bootstrap-admin",
    {
      method: "POST",
      body: JSON.stringify(params),
    },
    false
  );
}

export async function loginUser(
  email: string,
  password: string
): Promise<AuthTokenResponse> {
  const res = await authFetch<AuthTokenResponse>(
    "/api/v1/auth/login",
    {
      method: "POST",
      body: JSON.stringify({ email, password }),
    },
    false
  );
  setAuthTokens(res.access_token, res.csrf_token);
  return res;
}

export async function registerUser(params: {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
}): Promise<AuthUser> {
  return authFetch<AuthUser>(
    "/api/v1/auth/register",
    {
      method: "POST",
      body: JSON.stringify(params),
    },
    false
  );
}

export async function fetchCurrentUser(): Promise<AuthUser> {
  return authFetch<AuthUser>("/api/v1/auth/me", { method: "GET" });
}

export async function logoutUser(): Promise<void> {
  const csrf = getCsrfToken();
  try {
    await authFetch<{ message: string }>(
      "/api/v1/auth/logout",
      {
        method: "POST",
        headers: csrf ? { "X-CSRF-Token": csrf } : {},
      },
      false
    );
  } finally {
    clearAuthTokens();
  }
}

export async function changePassword(params: {
  current_password: string;
  new_password: string;
  confirm_new_password: string;
}): Promise<{ message: string }> {
  const res = await authFetch<{ message: string }>("/api/v1/auth/change-password", {
    method: "POST",
    body: JSON.stringify(params),
  });
  clearAuthTokens();
  return res;
}

export async function adminListUsers(params: {
  page?: number;
  page_size?: number;
  search?: string;
  role?: string;
  is_active?: string;
}): Promise<PaginatedAuthResult<AuthUser>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", String(params.page));
  if (params.page_size) query.set("page_size", String(params.page_size));
  if (params.search) query.set("search", params.search);
  if (params.role) query.set("role", params.role);
  if (params.is_active) query.set("is_active", params.is_active);
  return authFetch<PaginatedAuthResult<AuthUser>>(
    `/api/v1/admin/users?${query.toString()}`,
    { method: "GET" }
  );
}

export async function adminCreateUser(params: {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
  role: UserRole;
  is_active: boolean;
}): Promise<AuthUser> {
  return authFetch<AuthUser>("/api/v1/admin/users", {
    method: "POST",
    body: JSON.stringify(params),
  });
}

export async function adminUpdateUserRole(
  userId: number,
  role: UserRole
): Promise<AuthUser> {
  return authFetch<AuthUser>(`/api/v1/admin/users/${userId}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export async function adminUpdateUserStatus(
  userId: number,
  is_active: boolean
): Promise<AuthUser> {
  return authFetch<AuthUser>(`/api/v1/admin/users/${userId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ is_active }),
  });
}

export async function adminListAuditLogs(params: {
  page?: number;
  page_size?: number;
  action?: string;
  outcome?: string;
}): Promise<PaginatedAuthResult<AuditLogItem>> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", String(params.page));
  if (params.page_size) query.set("page_size", String(params.page_size));
  if (params.action) query.set("action", params.action);
  if (params.outcome) query.set("outcome", params.outcome);
  return authFetch<PaginatedAuthResult<AuditLogItem>>(
    `/api/v1/admin/audit-logs?${query.toString()}`,
    { method: "GET" }
  );
}

