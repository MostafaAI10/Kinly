import type { AuthTokenResponse, Lang } from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL || "/api/v1").replace(/\/$/, "");
const STORAGE_KEY = "kinly.session.v1";

export interface StoredSession {
  access_token: string;
  refresh_token: string;
  user: AuthTokenResponse["user"];
}

export function loadSession(): StoredSession | null {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? (JSON.parse(raw) as StoredSession) : null;
  } catch {
    return null;
  }
}

export function saveSession(session: StoredSession | null): void {
  if (!session) {
    localStorage.removeItem(STORAGE_KEY);
    return;
  }
  localStorage.setItem(STORAGE_KEY, JSON.stringify(session));
}

export class ApiError extends Error {
  status: number;
  code: string;
  messageAr?: string;

  constructor(status: number, code: string, message: string, messageAr?: string) {
    super(message);
    this.status = status;
    this.code = code;
    this.messageAr = messageAr;
  }

  localized(lang: Lang): string {
    return lang === "ar" && this.messageAr ? this.messageAr : this.message;
  }
}

async function tryRefresh(): Promise<StoredSession | null> {
  const session = loadSession();
  if (!session?.refresh_token) return null;
  const resp = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: session.refresh_token }),
  });
  if (!resp.ok) {
    saveSession(null);
    return null;
  }
  const data = (await resp.json()) as AuthTokenResponse;
  const updated: StoredSession = {
    access_token: data.access_token,
    refresh_token: data.refresh_token,
    user: data.user,
  };
  saveSession(updated);
  return updated;
}

export async function apiRequest<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    formData?: FormData;
    lang?: Lang;
    auth?: boolean;
    retryOn401?: boolean;
  } = {}
): Promise<T> {
  const { method = "GET", body, formData, lang = "en", auth = true, retryOn401 = true } = options;
  const headers: Record<string, string> = { "Accept-Language": lang };
  if (!formData && body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  const session = auth ? loadSession() : null;
  if (session?.access_token) {
    headers.Authorization = `Bearer ${session.access_token}`;
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    method,
    headers,
    body: formData ?? (body !== undefined ? JSON.stringify(body) : undefined),
  });

  if (resp.status === 401 && auth && retryOn401 && session?.refresh_token) {
    const refreshed = await tryRefresh();
    if (refreshed) {
      return apiRequest<T>(path, { ...options, retryOn401: false });
    }
  }

  if (!resp.ok) {
    let payload: { error?: { code?: string; message?: string; message_ar?: string } } = {};
    try {
      payload = await resp.json();
    } catch {
      /* ignore non-JSON errors */
    }
    throw new ApiError(
      resp.status,
      payload.error?.code || `http_${resp.status}`,
      payload.error?.message || `Request failed (${resp.status})`,
      payload.error?.message_ar
    );
  }

  if (resp.status === 204) return undefined as T;
  return (await resp.json()) as T;
}
