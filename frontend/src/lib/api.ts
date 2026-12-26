import type { AuthTokens, User } from "./types";

/**
 * Browser client for the Kinly backend. Every call goes to `<server>/api/v1/...` with the
 * signed-in user's bearer token; an expired token is renewed once with the rotating refresh token.
 */

const SESSION_KEY = "kinly.session";

export type Session = { accessToken: string; refreshToken: string; user: User };

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly messageAr: string;

  constructor(status: number, code: string, message: string, messageAr?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.messageAr = messageAr ?? message;
  }
}

export function errorMessage(error: unknown, lang: "en" | "ar"): string {
  if (error instanceof ApiError) return lang === "ar" ? error.messageAr : error.message;
  return lang === "ar" ? "حدث خطأ غير متوقع." : "Something went wrong.";
}

export function defaultApiBase(): string {
  const fromEnv: unknown = import.meta.env["VITE_API_BASE_URL"];
  if (typeof fromEnv === "string") {
    const trimmed = fromEnv.trim();
    if (trimmed === "/") return "";
    if (trimmed !== "") return trimmed.replace(/\/$/, "");
  }
  return "http://localhost:8000";
}

export function getApiBase(): string {
  return defaultApiBase();
}

let session: Session | null = null;
let language: "en" | "ar" = "en";
const listeners = new Set<(s: Session | null) => void>();

export function setApiLanguage(lang: "en" | "ar"): void {
  language = lang;
}

export function loadSession(): Session | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(SESSION_KEY);
  if (raw === null) return null;
  try {
    const parsed: Session = JSON.parse(raw);
    session = typeof parsed.accessToken === "string" ? parsed : null;
  } catch {
    session = null;
  }
  return session;
}

export function setSession(next: Session | null): void {
  session = next;
  if (next === null) window.localStorage.removeItem(SESSION_KEY);
  else window.localStorage.setItem(SESSION_KEY, JSON.stringify(next));
  for (const listener of listeners) listener(next);
}

export function onSessionChange(listener: (s: Session | null) => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export function sessionFromTokens(tokens: AuthTokens): Session {
  return {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    user: tokens.user,
  };
}

type Query = Record<string, string | number | boolean | null | undefined>;
type Options = { method?: string; body?: unknown; query?: Query; form?: FormData; auth?: boolean };

async function send(path: string, opts: Options): Promise<Response> {
  const base = getApiBase();
  const url = base
    ? new URL(`${base}/api/v1${path}`)
    : new URL(`/api/v1${path}`, typeof window !== "undefined" ? window.location.origin : "http://localhost:8000");
  for (const [key, value] of Object.entries(opts.query ?? {})) {
    if (value !== null && value !== undefined && value !== "")
      url.searchParams.set(key, String(value));
  }
  const headers: Record<string, string> = { "Accept-Language": language };
  if (opts.auth !== false && session) headers["Authorization"] = `Bearer ${session.accessToken}`;
  const init: RequestInit = { method: opts.method ?? "GET", headers };
  if (opts.form) init.body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(opts.body);
  }
  try {
    return await fetch(url, init);
  } catch {
    throw new ApiError(
      0,
      "network",
      `Can't reach the Kinly server at ${getApiBase()}. Check that it is running and allows this website.`,
      `تعذّر الوصول إلى خادم كينلي على ${getApiBase()}. تأكد من أنه يعمل ويسمح بهذا الموقع.`,
    );
  }
}

type ErrorBody = {
  error?: {
    code?: string;
    message?: string;
    message_ar?: string;
    details?: { fields?: { loc?: (string | number)[]; msg?: string }[] };
  };
};

async function finish<T>(res: Response): Promise<T> {
  if (res.ok) {
    const data: T = await res.json();
    return data;
  }
  let body: ErrorBody = {};
  try {
    body = await res.json();
  } catch {
    body = {};
  }
  const err = body.error ?? {};
  const field = err.details?.fields?.[0];
  const suffix = field ? ` (${String(field.loc?.at(-1) ?? "")}: ${field.msg ?? ""})` : "";
  const message = (err.message ?? `Request failed (${res.status})`) + suffix;
  throw new ApiError(
    res.status,
    err.code ?? `http_${res.status}`,
    message,
    (err.message_ar ?? message) + suffix,
  );
}

let refreshing: Promise<boolean> | null = null;

/** Rotating refresh tokens: a replayed token revokes the whole session, so only one refresh runs at a time. */
function refreshSession(): Promise<boolean> {
  refreshing ??= (async () => {
    const current = session;
    if (!current) return false;
    try {
      const res = await send("/auth/refresh", {
        method: "POST",
        body: { refresh_token: current.refreshToken },
        auth: false,
      });
      const tokens = await finish<AuthTokens>(res);
      setSession(sessionFromTokens(tokens));
      return true;
    } catch {
      return false;
    }
  })().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

export async function api<T>(path: string, opts: Options = {}): Promise<T> {
  const res = await send(path, opts);
  if (res.status === 401 && opts.auth !== false && session) {
    if (await refreshSession()) return finish<T>(await send(path, opts));
    setSession(null);
  }
  return finish<T>(res);
}

export const post = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "POST", body: body ?? {} });
export const put = <T>(path: string, body: unknown) => api<T>(path, { method: "PUT", body });
export const patch = <T>(path: string, body?: unknown) =>
  api<T>(path, { method: "PATCH", body: body ?? {} });
export const del = <T>(path: string) => api<T>(path, { method: "DELETE" });
