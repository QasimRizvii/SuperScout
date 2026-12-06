/**
 * SuperScout Frontend — In-Memory Access Token & Refresh Session Manager
 *
 * Security design:
 * - Short-lived JWT access tokens live strictly in memory (never localStorage).
 * - Long-lived refresh tokens live in HttpOnly cookies scoped to /api/v1/auth.
 * - CSRF double-submit tokens are attached on refresh/logout requests.
 */
import type { AuthTokenResponse } from "@/types/auth";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

let accessToken: string | null = null;
let csrfToken: string | null = null;
let refreshInFlight: Promise<AuthTokenResponse | null> | null = null;
let onUnauthorizedHandler: (() => void) | null = null;

export function setAuthTokens(access: string | null, csrf: string | null): void {
  accessToken = access;
  csrfToken = csrf;
}

export function getAccessToken(): string | null {
  return accessToken;
}

export function getCsrfToken(): string | null {
  if (csrfToken) return csrfToken;
  if (typeof document === "undefined") return null;
  const match = document.cookie
    .split("; ")
    .find((row) => row.startsWith("superscout_csrf="));
  return match ? decodeURIComponent(match.split("=")[1] ?? "") : null;
}

export function clearAuthTokens(): void {
  accessToken = null;
  csrfToken = null;
}

export function registerUnauthorizedHandler(cb: (() => void) | null): void {
  onUnauthorizedHandler = cb;
}

export function notifyUnauthorized(): void {
  clearAuthTokens();
  if (onUnauthorizedHandler) {
    onUnauthorizedHandler();
  }
}

export async function refreshAccessToken(): Promise<AuthTokenResponse | null> {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  refreshInFlight = (async () => {
    const csrf = getCsrfToken();
    if (!csrf) {
      return null;
    }

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/auth/refresh`, {
        method: "POST",
        credentials: "include",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": csrf,
        },
      });
      if (!response.ok) {
        clearAuthTokens();
        return null;
      }
      const data = (await response.json()) as AuthTokenResponse;
      setAuthTokens(data.access_token, data.csrf_token);
      return data;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}
