import type { components } from "./schema";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type User = components["schemas"]["User"];
export type Item = components["schemas"]["Item"];
export type CategoryCount = components["schemas"]["Category"];
export type ImportJob = components["schemas"]["ImportJob"];
export type ImportRow = components["schemas"]["ImportRow"];
export type LoginResponse = components["schemas"]["LoginResponse"];
export type ItemAuditEntry = components["schemas"]["ItemAudit"];
export type ItemWriteInput = components["schemas"]["ItemWriteRequest"];
export type ItemUpdateInput = components["schemas"]["PatchedItemUpdateRequest"];
export type Ownership = components["schemas"]["OwnershipEnum"];

export type Paginated<T> = {
  count: number;
  page: number;
  page_size: number;
  num_pages: number;
  results: T[];
};

export class ApiError extends Error {
  status: number;
  body: unknown;

  constructor(status: number, message: string, body: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

const AUTH_KEY = "equipregister.auth";

export function readAuth(): LoginResponse | null {
  if (typeof window === "undefined") return null;
  const raw = window.localStorage.getItem(AUTH_KEY);
  if (!raw) return null;
  try {
    const parsed = JSON.parse(raw) as LoginResponse;
    return parsed?.access ? parsed : null;
  } catch {
    return null;
  }
}

export function writeAuth(auth: LoginResponse): void {
  window.localStorage.setItem(AUTH_KEY, JSON.stringify(auth));
}

export function clearAuth(): void {
  window.localStorage.removeItem(AUTH_KEY);
}

type QueryValue = string | number | undefined | null;

export function withQuery(path: string, query?: Record<string, QueryValue>): string {
  if (!query) return path;
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value === undefined || value === null || value === "") continue;
    params.set(key, String(value));
  }
  const qs = params.toString();
  return qs ? `${path}?${qs}` : path;
}

function readDetail(body: unknown, status: number): string {
  if (typeof body === "string" && body.trim()) return body;
  if (body && typeof body === "object") {
    const record = body as Record<string, unknown>;
    if (typeof record.detail === "string") return record.detail;
    // DRF field errors: { field: ["message", ...] }
    const parts: string[] = [];
    for (const [field, value] of Object.entries(record)) {
      if (Array.isArray(value)) parts.push(`${field}: ${value.join(" ")}`);
      else if (typeof value === "string") parts.push(`${field}: ${value}`);
    }
    if (parts.length) return parts.join("; ");
  }
  if (status === 401) return "Your session expired. Sign in again.";
  if (status === 403) return "Your account is not allowed to do that.";
  return `Request failed (${status}).`;
}

async function refreshAccessToken(stored: LoginResponse): Promise<string | null> {
  const response = await fetch(`${API_BASE}/api/auth/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh: stored.refresh }),
  });
  if (!response.ok) return null;
  const data = (await response.json()) as { access?: string; refresh?: string };
  if (!data.access) return null;
  writeAuth({ ...stored, access: data.access, refresh: data.refresh ?? stored.refresh });
  return data.access;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit = {},
  allowRetry = true,
): Promise<T> {
  const auth = readAuth();
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  if (init.body && !(init.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (auth) headers.set("Authorization", `Bearer ${auth.access}`);

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });

  if (response.status === 401 && allowRetry && auth?.refresh) {
    const token = await refreshAccessToken(auth);
    if (token) return apiFetch<T>(path, init, false);
    clearAuth();
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let body: unknown = null;
  if (text) {
    try {
      body = JSON.parse(text);
    } catch {
      body = text;
    }
  }

  if (!response.ok) {
    throw new ApiError(response.status, readDetail(body, response.status), body);
  }
  return body as T;
}

// ---------------------------------------------------------------------- endpoints

export type ItemListParams = {
  search?: string;
  category?: string;
  ownership?: string;
  ordering?: string;
  page?: number;
  page_size?: number;
};

export function login(email: string, password: string) {
  return apiFetch<LoginResponse>("/api/auth/login/", {
    method: "POST",
    body: JSON.stringify({ email, password }),
  });
}

export function fetchItems(params: ItemListParams) {
  return apiFetch<Paginated<Item>>(withQuery("/api/items/", { ...params }));
}

export function fetchCategories() {
  return apiFetch<CategoryCount[]>("/api/items/categories/");
}

export function fetchImports() {
  return apiFetch<Paginated<ImportJob>>(withQuery("/api/imports/", { page_size: 25 }));
}

export function fetchImport(jobId: string | number) {
  return apiFetch<ImportJob>(`/api/imports/${jobId}/`);
}

export function fetchImportRows(jobId: string | number, status: string, page: number) {
  return apiFetch<Paginated<ImportRow>>(
    withQuery(`/api/imports/${jobId}/rows/`, { status, page, page_size: 50 }),
  );
}

export function uploadCsv(file: File, allowReimport = false) {
  const body = new FormData();
  body.append("file", file);
  // The API refuses the same bytes twice; this is the explicit "yes, I mean it".
  if (allowReimport) body.append("allow_reimport", "true");
  return apiFetch<ImportJob>("/api/imports/", { method: "POST", body });
}

export async function downloadTemplate(): Promise<void> {
  const auth = readAuth();
  const response = await fetch(`${API_BASE}/api/imports/template/`, {
    headers: auth ? { Authorization: `Bearer ${auth.access}` } : {},
  });
  if (!response.ok) throw new ApiError(response.status, "Could not download the template.", null);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = "equipment-import-template.csv";
  link.click();
  URL.revokeObjectURL(url);
}

export function fetchItem(sku: string) {
  return apiFetch<Item>(`/api/items/${encodeURIComponent(sku)}/`);
}

export function fetchItemHistory(sku: string) {
  return apiFetch<Paginated<ItemAuditEntry>>(withQuery("/api/items/history/", { sku }));
}

export function createItem(body: ItemWriteInput) {
  return apiFetch<Item>("/api/items/", { method: "POST", body: JSON.stringify(body) });
}

export function updateItem(sku: string, body: ItemUpdateInput) {
  return apiFetch<Item>(`/api/items/${encodeURIComponent(sku)}/`, {
    method: "PATCH",
    body: JSON.stringify(body),
  });
}

export function deleteItem(sku: string) {
  return apiFetch<void>(`/api/items/${encodeURIComponent(sku)}/`, { method: "DELETE" });
}
