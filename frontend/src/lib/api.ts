const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

type TokenProvider = () => Promise<string | null | undefined>;

function formatDetail(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{loc, msg}]
    return detail
      .map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : String(d)))
      .join("; ");
  }
  return fallback;
}

class ApiClient {
  private baseUrl: string;
  private token: string | null = null;
  private tokenProvider: TokenProvider | null = null;
  private onUnauthorized: (() => void) | null = null;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  setToken(token: string | null) {
    this.token = token;
  }

  /** Lets the client ask the auth layer for a fresh token before each request. */
  setTokenProvider(provider: TokenProvider | null) {
    this.tokenProvider = provider;
  }

  setUnauthorizedHandler(handler: (() => void) | null) {
    this.onUnauthorized = handler;
  }

  private async authHeaders(): Promise<Record<string, string>> {
    const fresh = this.tokenProvider ? await this.tokenProvider() : null;
    const token = fresh ?? this.token;
    return token ? { Authorization: `Bearer ${token}` } : {};
  }

  private async fail(res: Response): Promise<never> {
    if (res.status === 401 && this.onUnauthorized) this.onUnauthorized();
    const error = await res.json().catch(() => ({ detail: res.statusText }));
    throw new ApiError(formatDetail(error.detail, `API error: ${res.status}`), res.status);
  }

  private async request<T>(path: string, options: RequestInit = {}): Promise<T> {
    const headers: Record<string, string> = {
      "Content-Type": "application/json",
      ...(await this.authHeaders()),
      ...(options.headers as Record<string, string>),
    };

    const res = await fetch(`${this.baseUrl}${path}`, { ...options, headers });
    if (!res.ok) return this.fail(res);
    if (res.status === 204) return undefined as T;
    return res.json();
  }

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  get<T = any>(path: string, opts?: { params?: Record<string, string | number | boolean | undefined | null> }) {
    let url = path;
    if (opts?.params) {
      const sp = new URLSearchParams();
      for (const [k, v] of Object.entries(opts.params)) {
        if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
      }
      const qs = sp.toString();
      if (qs) url += (path.includes("?") ? "&" : "?") + qs;
    }
    return this.request<T>(url);
  }

  post<T>(path: string, body?: unknown) {
    return this.request<T>(path, {
      method: "POST",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  }

  put<T>(path: string, body: unknown) {
    return this.request<T>(path, { method: "PUT", body: JSON.stringify(body) });
  }

  patch<T>(path: string, body: unknown) {
    return this.request<T>(path, { method: "PATCH", body: JSON.stringify(body) });
  }

  delete(path: string) {
    return this.request(path, { method: "DELETE" });
  }

  /** Multipart upload. Extra string fields are sent alongside the file. */
  async upload<T>(
    path: string,
    file: File,
    fields: Record<string, string | undefined> = {},
    fieldName: string = "file"
  ): Promise<T> {
    const formData = new FormData();
    formData.append(fieldName, file);
    for (const [key, value] of Object.entries(fields)) {
      if (value !== undefined && value !== "") formData.append(key, value);
    }
    // Do NOT set Content-Type: the browser adds the multipart boundary.
    const res = await fetch(`${this.baseUrl}${path}`, {
      method: "POST",
      headers: await this.authHeaders(),
      body: formData,
    });
    if (!res.ok) return this.fail(res);
    return res.json();
  }

  /** Fetch a binary resource with auth (images / PDFs / generated deliverables). */
  async blob(path: string): Promise<{ blob: Blob; filename: string | null }> {
    const res = await fetch(`${this.baseUrl}${path}`, { headers: await this.authHeaders() });
    if (!res.ok) return this.fail(res);
    const disposition = res.headers.get("content-disposition") || "";
    const match = /filename="?([^";]+)"?/i.exec(disposition);
    return { blob: await res.blob(), filename: match ? match[1] : null };
  }

  /** Download a file through the browser using an authenticated request. */
  async download(path: string, fallbackName = "download") {
    const { blob, filename } = await this.blob(path);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || fallbackName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }
}

export const api = new ApiClient(`${API_URL}/api/v1`);
export default api;
