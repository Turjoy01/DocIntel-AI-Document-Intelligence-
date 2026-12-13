import type {
  ActivityEntry,
  CrossVerifyReport,
  Draft,
  Health,
  Invoice,
  InvoiceSummary,
  LedgerResponse,
  PartnersResponse,
  RegisterReadyResult,
  SearchHit,
  Stats,
  TaxCode,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

function detailMessage(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const { detail } = body as { detail: unknown };
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d?.msg ?? String(d)).join("; ");
  }
  return fallback;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api${path}`, init);
  if (!res.ok) {
    const body = await res.json().catch(() => null);
    throw new ApiError(detailMessage(body, `${res.status} ${res.statusText}`), res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  health: () => request<Health>("/health"),
  stats: () => request<Stats>("/stats"),
  invoices: () => request<InvoiceSummary[]>("/invoices"),
  invoice: (id: string) => request<Invoice>(`/invoices/${id}`),
  upload: (files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    return request<InvoiceSummary[]>("/invoices", { method: "POST", body: form });
  },
  saveDraft: (id: string, draft: Draft) => request<Invoice>(`/invoices/${id}/draft`, json("PUT", draft)),
  resolveAnnotation: (id: string, index: number, action: "apply" | "dismiss") =>
    request<Invoice>(`/invoices/${id}/annotations/${index}`, json("POST", { action })),
  reextract: (id: string) => request<Invoice>(`/invoices/${id}/reextract`, { method: "POST" }),
  hold: (id: string, reason: string) => request<Invoice>(`/invoices/${id}/hold`, json("POST", { reason })),
  release: (id: string) => request<Invoice>(`/invoices/${id}/release`, { method: "POST" }),
  reject: (id: string, reason: string) => request<Invoice>(`/invoices/${id}/reject`, json("POST", { reason })),
  payload: (id: string) => request<Record<string, unknown>>(`/invoices/${id}/payload`),
  register: (id: string) => request<Invoice>(`/invoices/${id}/register`, { method: "POST" }),
  registerReady: () => request<RegisterReadyResult>("/invoices/register-ready", { method: "POST" }),
  remove: (id: string) => request<void>(`/invoices/${id}`, { method: "DELETE" }),
  invoiceActivity: (id: string) => request<ActivityEntry[]>(`/invoices/${id}/activity`),
  activity: (limit: number) => request<ActivityEntry[]>(`/activity?limit=${limit}`),
  partners: () => request<PartnersResponse>("/partners"),
  refreshPartners: () => request<PartnersResponse>("/partners/refresh", { method: "POST" }),
  ledger: () => request<LedgerResponse>("/ledger"),
  taxCodes: () => request<TaxCode[]>("/tax-codes"),
  search: (params: { q?: string; mode?: "hybrid" | "keyword" | "semantic"; status?: string; min_amount?: string; max_amount?: string }) => {
    const sp = new URLSearchParams();
    if (params.q) sp.set("q", params.q);
    if (params.mode) sp.set("mode", params.mode);
    if (params.status) sp.set("status", params.status);
    if (params.min_amount) sp.set("min_amount", params.min_amount);
    if (params.max_amount) sp.set("max_amount", params.max_amount);
    return request<SearchHit[]>(`/search?${sp.toString()}`);
  },
  crossVerify: (sourceId: string, targetId: string) =>
    request<CrossVerifyReport>("/cross-verify", json("POST", { source_id: sourceId, target_id: targetId })),
  reset: () => request<unknown>("/reset", { method: "POST" }),
};

export const pageUrl = (id: string, page: number) => `/api/invoices/${id}/pages/${page}`;
export const fileUrl = (id: string) => `/api/invoices/${id}/file`;
