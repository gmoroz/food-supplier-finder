import createClient from "openapi-fetch";
import { apiResult } from "./http";

type Health = Record<string, string>;
type paths = {
  "/health": {
    get: { responses: { 200: { content: { "application/json": Health } } } };
  };
};

const client = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => fetch(request),
});

/** Загружает признак готовности бэкенда. */
export function getHealth(signal?: AbortSignal): Promise<Health> {
  return apiResult((requestSignal) => client.GET("/health", { signal: requestSignal }), signal);
}
