const TOKEN_STORAGE_KEY = "architect-ai-tokens";
export const BLUEPRINTS_UPDATED_EVENT = "architect:blueprints-updated";

export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "").replace(/\/$/, "");

export interface StoredTokens {
  accessToken: string;
  refreshToken: string;
}

export function apiUrl(path: string): string {
  if (/^https?:\/\//i.test(path)) return path;
  const normalized = path.startsWith("/") ? path : `/${path}`;
  return `${API_BASE_URL}${normalized}`;
}

export function getStoredTokens(): StoredTokens | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = localStorage.getItem(TOKEN_STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (parsed?.accessToken && parsed?.refreshToken) {
      return { accessToken: parsed.accessToken, refreshToken: parsed.refreshToken };
    }
    return null;
  } catch {
    return null;
  }
}

export function setStoredTokens(tokens: StoredTokens): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.setItem(TOKEN_STORAGE_KEY, JSON.stringify(tokens));
  } catch {
    // Ignore storage errors
  }
}

export function clearStoredTokens(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

export function notifyBlueprintsUpdated(): void {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new Event(BLUEPRINTS_UPDATED_EVENT));
}

export function extractErrorMessage(data: unknown, fallback: string): string {
  if (data && typeof data === "object") {
    const record = data as Record<string, unknown>;
    if (typeof record.error === "string" && record.error) return record.error;
    if (typeof record.detail === "string" && record.detail) return record.detail;
    if (typeof record.message === "string" && record.message) return record.message;
  }
  return fallback;
}

let refreshInFlight: Promise<StoredTokens | null> | null = null;

async function refreshTokens(): Promise<StoredTokens | null> {
  const existing = getStoredTokens();
  if (!existing?.refreshToken) return null;
  if (refreshInFlight) return refreshInFlight;

  refreshInFlight = (async () => {
    try {
      const res = await fetch(apiUrl("/api/auth/refresh"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refreshToken: existing.refreshToken }),
      });
      if (!res.ok) {
        clearStoredTokens();
        return null;
      }
      const data = await res.json();
      if (data?.accessToken && data?.refreshToken) {
        const next: StoredTokens = {
          accessToken: data.accessToken,
          refreshToken: data.refreshToken,
        };
        setStoredTokens(next);
        return next;
      }
      clearStoredTokens();
      return null;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();

  return refreshInFlight;
}

export async function apiFetch(
  path: string,
  init: RequestInit = {},
  options: { auth?: boolean; retryOn401?: boolean } = {}
): Promise<Response> {
  const useAuth = options.auth ?? true;
  const retryOn401 = options.retryOn401 ?? true;

  const headers = new Headers(init.headers);
  if (useAuth) {
    const tokens = getStoredTokens();
    if (tokens?.accessToken && !headers.has("Authorization")) {
      headers.set("Authorization", `Bearer ${tokens.accessToken}`);
    }
  }
  if (init.body && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  let res = await fetch(apiUrl(path), { ...init, headers });

  if (res.status === 401 && useAuth && retryOn401 && getStoredTokens()?.refreshToken) {
    const refreshed = await refreshTokens();
    if (refreshed?.accessToken) {
      headers.set("Authorization", `Bearer ${refreshed.accessToken}`);
      res = await fetch(apiUrl(path), { ...init, headers });
    }
  }

  return res;
}
