import createClient from "openapi-fetch";
import { apiResult } from "./http";
import type { components, paths } from "../generated/openapi";

export type SearchHistoryEntry = components["schemas"]["SearchHistoryEntry"];

export interface Fact {
  value: string;
  evidence_text: string;
  source_url: string;
}
export interface Declaration {
  number: string;
  product: string;
  valid_until: string | null;
  url: string;
}
export interface Declarations {
  status: "found" | "not_found" | "check_failed";
  active_count: number;
  checked_count: number;
  latest: Declaration[];
}
export interface Supplier {
  domain: string;
  name: string;
  site_url: string;
  source_url: string;
  supplier_type: "manufacturer" | "distributor" | "wholesaler" | "unknown";
  category_match: "yes" | "partial" | "no";
  region_match: "in_region" | "delivers" | "other_region" | "unknown";
  offering: Fact | null;
  city: Fact | null;
  address: Fact | null;
  work_region: Fact | null;
  min_order: Fact | null;
  price: Fact | null;
  delivery: Fact | null;
  documents: Fact | null;
  phones: string[];
  emails: string[];
  legal: {
    inn: string;
    status: "active" | "inactive" | "check_failed";
    legal_name: string | null;
    registered_on: string | null;
  } | null;
  declarations: Declarations | null;
  score: {
    relevance: number;
    region: number;
    contacts: number;
    terms: number;
    legal: number;
    documents: number;
    total: number;
    why: string;
  };
  in_shortlist: boolean;
  note: string | null;
}
export interface Search {
  id: string;
  category: string;
  region: string;
  status: "running" | "done" | "failed";
  failure: {
    reason: "no_candidates" | "source_rejected" | "stalled";
    retryable: boolean;
    retry_after_seconds: number;
  } | null;
  created_at: string;
  finished_at: string | null;
  can_refresh: boolean;
  progress: {
    sites_total: number;
    sites_processed: number;
    suppliers_found: number;
    not_suppliers: number;
    failed_sites: number;
  };
  suppliers: Supplier[];
  unavailable_sources: ("yandex" | "productcenter")[];
  previous_search_id: string | null;
}
export interface Region {
  name: string;
  region: string | null;
}
export interface SearchCreate {
  category: string;
  region: string;
  refresh: boolean;
}
type Json<T> = { content: { "application/json": T } };
type Paths = {
  "/api/v1/access": { get: { responses: { 204: never } } };
  "/api/v1/regions": { get: { responses: { 200: Json<Region[]> } } };
  "/api/v1/shortlist": { get: { responses: { 200: Json<Supplier[]> } } };
  "/api/v1/shortlist/{domain}": {
    put: { parameters: { path: { domain: string } }; responses: { 204: never } };
    delete: { parameters: { path: { domain: string } }; responses: { 204: never } };
  };
  "/api/v1/notes/{domain}": {
    put: {
      parameters: { path: { domain: string } };
      requestBody: Json<{ text: string }>;
      responses: { 204: never };
    };
  };
  "/api/v1/scoring": { get: { responses: { 200: Json<{ weights: Record<string, number> }> } } };
  "/api/v1/searches": {
    get: paths["/api/v1/searches"]["get"];
    post: { requestBody: Json<SearchCreate>; responses: { 200: Json<Search> } };
  };
  "/api/v1/searches/{search_id}": {
    get: { parameters: { path: { search_id: string } }; responses: { 200: Json<Search> } };
  };
};
const client = createClient<Paths & Pick<paths, "/api/v1/suppliers/{domain}/inquiry">>({
  baseUrl: window.location.origin,
  fetch: (request) => fetch(request),
});
client.use({
  onResponse({ response }) {
    if (response.status === 401) window.dispatchEvent(new Event("access-denied"));
    return response;
  },
});
const headers = (key = localStorage.getItem("access-key") ?? "") => ({ "X-Access-Key": key });

export type InquiryCreate = components["schemas"]["InquiryCreate"];
export type InquiryRead = components["schemas"]["InquiryRead"];

/** Создаёт черновик письма для указанного домена и параметров закупки. */
export function createInquiry(domain: string, body: InquiryCreate): Promise<InquiryRead> {
  return apiResult(
    (signal) =>
      client.POST("/api/v1/suppliers/{domain}/inquiry", {
        params: { path: { domain } },
        body,
        headers: headers(),
        signal,
      }),
    undefined,
    120_000,
  );
}

/** Загружает справочник регионов. */
export function getRegions(signal?: AbortSignal): Promise<Region[]> {
  return apiResult(
    (requestSignal) => client.GET("/api/v1/regions", { headers: headers(), signal: requestSignal }),
    signal,
  );
}

/** Загружает сохранённых поставщиков. */
export function getShortlist(signal?: AbortSignal): Promise<Supplier[]> {
  return apiResult(
    (requestSignal) =>
      client.GET("/api/v1/shortlist", { headers: headers(), signal: requestSignal }),
    signal,
  );
}
/** Меняет отметку поставщика. */
export function setShortlist(domain: string, selected: boolean): Promise<undefined> {
  return apiResult((signal) =>
    selected
      ? client.PUT("/api/v1/shortlist/{domain}", {
          params: { path: { domain } },
          headers: headers(),
          signal,
        })
      : client.DELETE("/api/v1/shortlist/{domain}", {
          params: { path: { domain } },
          headers: headers(),
          signal,
        }),
  );
}
/** Сохраняет заметку поставщика. */
export function saveNote(domain: string, text: string): Promise<undefined> {
  return apiResult((signal) =>
    client.PUT("/api/v1/notes/{domain}", {
      params: { path: { domain } },
      body: { text },
      headers: headers(),
      signal,
    }),
  );
}
/** Загружает действующие веса рейтинга. */
export function getScoring(signal?: AbortSignal): Promise<{ weights: Record<string, number> }> {
  return apiResult(
    (requestSignal) => client.GET("/api/v1/scoring", { headers: headers(), signal: requestSignal }),
    signal,
  );
}

/** Проверяет ключ доступа; возвращает управление при ответе 204. */
export function checkAccess(key: string): Promise<undefined> {
  return apiResult((signal) => client.GET("/api/v1/access", { headers: headers(key), signal }));
}
/** Загружает историю поисков ключа. */
export function getSearchHistory(signal?: AbortSignal): Promise<SearchHistoryEntry[]> {
  return apiResult(
    (requestSignal) =>
      client.GET("/api/v1/searches", { headers: headers(), signal: requestSignal }),
    signal,
  );
}

/** Запускает поиск или возвращает существующий результат. */
export function createSearch(body: SearchCreate): Promise<Search> {
  return apiResult((signal) =>
    client.POST("/api/v1/searches", { body, headers: headers(), signal }),
  );
}
/** Загружает сохранённый поиск. */
export function getSearch(id: string, signal?: AbortSignal): Promise<Search> {
  return apiResult(
    (requestSignal) =>
      client.GET("/api/v1/searches/{search_id}", {
        params: { path: { search_id: id } },
        headers: headers(),
        signal: requestSignal,
      }),
    signal,
  );
}
