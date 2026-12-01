import createClient from "openapi-fetch";
import { apiResult } from "./http";

export type Item = {
  id: number;
  title: string;
  description: string;
  created_at: string;
  updated_at: string;
};
export type ItemList = {
  items: Item[];
  total: number;
};
export type ItemCreate = {
  title: string;
  description?: string;
};
type JsonResponse<T> = { content: { "application/json": T } };
type EmptyResponse = Record<string, never>;
type paths = {
  "/api/v1/items": {
    get: {
      parameters: { query?: { limit?: number; offset?: number } };
      responses: { 200: JsonResponse<ItemList> };
    };
    post: {
      requestBody: { content: { "application/json": ItemCreate } };
      responses: { 201: JsonResponse<Item> };
    };
  };
  "/api/v1/items/{item_id}": {
    get: { parameters: { path: { item_id: number } }; responses: { 200: JsonResponse<Item> } };
    delete: {
      parameters: { path: { item_id: number } };
      responses: { 204: EmptyResponse };
    };
  };
};

const client = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => fetch(request),
});
/** Загружает список items. */
export function listItems(limit = 20, offset = 0, signal?: AbortSignal): Promise<ItemList> {
  return apiResult(
    (requestSignal) =>
      client.GET("/api/v1/items", {
        params: { query: { limit, offset } },
        signal: requestSignal,
      }),
    signal,
  );
}

/** Загружает элемент по идентификатору. */
export function getItem(id: number, signal?: AbortSignal): Promise<Item> {
  return apiResult(
    (requestSignal) =>
      client.GET("/api/v1/items/{item_id}", {
        params: { path: { item_id: id } },
        signal: requestSignal,
      }),
    signal,
  );
}

/** Создаёт item. */
export function createItem(payload: ItemCreate): Promise<Item> {
  return apiResult((signal) => client.POST("/api/v1/items", { body: payload, signal }));
}

/** Удаляет item. */
export function deleteItem(id: number): Promise<undefined> {
  return apiResult<undefined>((signal) =>
    client.DELETE("/api/v1/items/{item_id}", {
      params: { path: { item_id: id } },
      signal,
    }),
  );
}
