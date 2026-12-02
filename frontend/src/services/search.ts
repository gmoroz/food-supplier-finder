import createClient from "openapi-fetch";
import { apiResult } from "./http";
import type { components, paths } from "../generated/openapi";

export type SearchHistoryEntry = components["schemas"]["SearchHistoryEntry"];

export type Fact = components["schemas"]["Fact"];
export type Declarations = components["schemas"]["Declarations"];
export type Supplier = components["schemas"]["SupplierRead"];
export type Search = components["schemas"]["SearchRead"];
export type Region = components["schemas"]["RegionOption"];
export type SearchCreate = components["schemas"]["SearchCreate"];
const client = createClient<paths>({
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
export function getScoring(signal?: AbortSignal): Promise<components["schemas"]["ScoringRead"]> {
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
