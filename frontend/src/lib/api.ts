export interface ApiEnvelope<T> {
  ok: boolean;
  data: T | null;
  error: { code: string; message: string; fields?: Record<string, string[]> } | null;
  meta?: { page: number; per_page: number; total: number; pages: number };
}

let accessToken: string | null = localStorage.getItem("fb_access_token");

export function setAccessToken(token: string | null) {
  accessToken = token;
  if (token) {
    localStorage.setItem("fb_access_token", token);
  } else {
    localStorage.removeItem("fb_access_token");
  }
}

export function getCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(^| )${name}=([^;]+)`));
  return match ? decodeURIComponent(match[2]) : "";
}

async function tryRefresh(): Promise<boolean> {
  const csrf = getCookie("fb_csrf");
  if (!csrf) return false;
  const resp = await fetch("/api/v1/auth/refresh", {
    method: "POST",
    credentials: "include",
    headers: { "X-CSRF-Token": csrf },
  });
  if (!resp.ok) return false;
  const body = (await resp.json()) as ApiEnvelope<{ token: string }>;
  if (body.ok && body.data?.token) {
    setAccessToken(body.data.token);
    return true;
  }
  return false;
}

export async function apiRequest<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<ApiEnvelope<T>> {
  const headers = new Headers(options.headers || {});
  if (!(options.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  if (accessToken) {
    headers.set("Authorization", `Bearer ${accessToken}`);
  }

  let resp: Response;
  try {
    resp = await fetch(path, {
      ...options,
      headers,
      credentials: "include",
    });
  } catch {
    return {
      ok: false,
      data: null,
      error: { code: "NETWORK_ERROR", message: "Unable to reach the server." },
    };
  }

  if (resp.status === 401 && retryOn401 && !path.includes("/auth/login") && !path.includes("/auth/refresh")) {
    const refreshed = await tryRefresh();
    if (refreshed) {
      return apiRequest<T>(path, options, false);
    }
    setAccessToken(null);
  }

  const json = (await resp.json().catch(() => ({
    ok: false,
    data: null,
    error: { code: "PARSE_ERROR", message: "Invalid server response." },
  }))) as ApiEnvelope<T>;
  return json;
}
