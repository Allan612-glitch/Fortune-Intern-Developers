import { fetchWithRetry } from "./retry";

const apiBase =
  import.meta.env.VITE_API_URL ||
  (import.meta.env.PROD
    ? "https://fortune-intern-developers-backend.vercel.app"
    : "");
const signedInKey = "fortune-intern-signed-in";
// The token lives only in this page's memory, where it cannot be read from storage later. After a
// reload, the sign-in cookie (which scripts cannot read) is exchanged for a new one.
let accessToken: string | null = null;
let staffSession = "";
// Tokens saved by earlier versions of the site.
for (const name of ["localStorage", "sessionStorage"] as const) {
  if (typeof window !== "undefined") window[name].removeItem("fortune-intern-access-token");
}

export function setStaffSession(token: string) {
  staffSession = token;
}

function apiUrl(path: string) {
  // Sign-in calls go through this website's own address (see vercel.json), because Safari
  // refuses the sign-in cookie when it comes from another site.
  if (import.meta.env.PROD && path.startsWith("/api/auth/")) return path;
  return `${apiBase}/${path.replace(/^\/+/, "")}`;
}

/** Photos in storage come as a path on the API; older ones are complete images already. */
export function photoSource(photo: string | null) {
  return photo?.startsWith("/api/") ? apiUrl(photo) : photo;
}

export function getAccessToken() {
  return accessToken;
}

/** Whether this browser has a session. Only a yes/no note is stored, never the token. */
export function isSignedIn() {
  return Boolean(accessToken || localStorage.getItem(signedInKey) || sessionStorage.getItem(signedInKey));
}

export function setAccessToken(token: string | null, rememberMe = true) {
  accessToken = token;
  localStorage.removeItem(signedInKey);
  sessionStorage.removeItem(signedInKey);
  if (!token) {
    setStaffSession("");
    return;
  }
  const storage = rememberMe ? localStorage : sessionStorage;
  storage.setItem(signedInKey, "1");
}

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

async function toApiError(response: Response, fallback: string) {
  let message = `${fallback} (${response.status})`;
  let code: string | undefined;
  try {
    const body = await response.json();
    if (typeof body.detail === "string") message = body.detail;
    else if (body.detail && typeof body.detail === "object") {
      if (typeof body.detail.message === "string") message = body.detail.message;
      if (typeof body.detail.code === "string") code = body.detail.code;
    } else if (typeof body.message === "string") {
      message = body.message;
    }
  } catch {
    // Keep the HTTP status when the response has no JSON error body.
  }
  return new ApiError(message, response.status, code);
}

const authRefreshRetryExemptPaths = new Set([
  "/api/auth/login",
  "/api/auth/register",
  "/api/auth/google",
  "/api/auth/verify-email",
  "/api/auth/forgot-password",
  "/api/auth/reset-password",
  "/api/auth/refresh",
  "/api/auth/logout",
]);

function shouldSkipRefreshRetry(path: string) {
  return authRefreshRetryExemptPaths.has(path.replace(/\/+$/, ""));
}

let refreshPromise: Promise<string | null> | null = null;

export function refreshAccessToken(): Promise<string | null> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const response = await fetchWithRetry(() => fetch(apiUrl("/api/auth/refresh"), {
          method: "POST",
          credentials: "include",
        }));
        if (response.status === 401 || response.status === 403) {
          setAccessToken(null);
          window.dispatchEvent(new Event("auth:session-expired"));
          return null;
        }
        if (!response.ok) throw await toApiError(response, "Token refresh failed");
        const result: { access_token: string; remember_me: boolean } = await response.json();
        setAccessToken(result.access_token, result.remember_me);
        return result.access_token;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

async function authorizedFetch(path: string, init: RequestInit) {
  // Only requests that change nothing when repeated.
  const repeatable = !init.method || init.method === "GET" || path === "/api/auth/login";
  const sendOnce = () => {
    const headers = new Headers(init.headers);
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    if (staffSession && /^\/app\/admin(?:\/|$)/.test(window.location.pathname)) {
      headers.set("X-Staff-Session", staffSession);
    }
    if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    return fetch(apiUrl(path), {
      ...init,
      headers,
      credentials: "include",
    });
  };
  if (!accessToken && isSignedIn() && !shouldSkipRefreshRetry(path)) await refreshAccessToken();
  const send = () => (repeatable ? fetchWithRetry(sendOnce) : sendOnce());

  const response = await send();
  if (
    response.status === 401 &&
    getAccessToken() &&
    !shouldSkipRefreshRetry(path)
  ) {
    const token = await refreshAccessToken();
    if (token) return send();
  }
  if (staffSession && response.status === 403) {
    const body = await response.clone().json().catch(() => null);
    if (body?.detail?.code === "staff_session_required") {
      setStaffSession("");
      window.dispatchEvent(new Event("auth:staff-session-expired"));
    }
  }
  return response;
}

export async function apiRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await authorizedFetch(path, init);
  if (!response.ok) throw await toApiError(response, "Request failed");

  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function apiBlob(path: string, init: RequestInit = {}) {
  const response = await authorizedFetch(path, init);
  if (!response.ok) throw await toApiError(response, "Download failed");
  return response.blob();
}
