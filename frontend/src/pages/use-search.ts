import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";
import { ApiError } from "../services/http";
import { REGION_SELECTION_ERROR } from "../lib/regions";
import { createSearch, getRegions, getSearch } from "../services/search";
import type { Search, SearchCreate } from "../services/search";

function sameQuery(search: Search | undefined, submitted: SearchCreate) {
  return search?.category === submitted.category && search.region === submitted.region;
}

/** Перечитывает историю поисков, когда открытый поиск завершился. */
function useHistoryRefreshOnFinish(status: Search["status"] | undefined, key: string) {
  const cache = useQueryClient();
  const previousStatus = useRef(status);
  useEffect(() => {
    // Запись истории загружена, пока поиск шёл: после завершения её статус и число поставщиков устарели.
    if (previousStatus.current === "running" && status !== "running") {
      void cache.invalidateQueries({ queryKey: ["search-history", key] });
    }
    previousStatus.current = status;
  }, [cache, key, status]);
}

/** Управляет загрузкой, обновлением и повтором поиска. */
export function useSearch(key: string) {
  const [params, setParams] = useSearchParams();
  const id = params.get("search");
  const cache = useQueryClient();
  const [retry, setRetry] = useState<{ searchId: string | null; deadline: number }>();
  const [now, setNow] = useState(() => Date.now());
  const regions = useQuery({
    queryKey: ["regions", key],
    queryFn: ({ signal }) => getRegions(signal),
    enabled: Boolean(key),
    staleTime: Infinity,
    gcTime: Infinity,
    retry: false,
  });
  const search = useQuery({
    queryKey: ["search", id, key],
    queryFn: ({ signal }) => getSearch(id ?? "", signal),
    enabled: Boolean(id && key),
    refetchInterval: (query) => (query.state.data?.status === "running" ? 2000 : false),
    retry: false,
  });
  useHistoryRefreshOnFinish(search.data?.status, key);
  const previous = useQuery({
    queryKey: ["search", search.data?.previous_search_id, key],
    queryFn: ({ signal }) => getSearch(search.data?.previous_search_id ?? "", signal),
    enabled: Boolean(key && search.data?.status === "failed" && search.data.previous_search_id),
    retry: false,
  });
  const create = useMutation({
    mutationFn: createSearch,
    onSuccess: (next) => {
      void cache.invalidateQueries({ queryKey: ["search-history", key] });
      cache.setQueryData(["search", next.id, key], next);
      setRetry(undefined);
      setParams({ search: next.id });
    },
    onError: (error, submitted) => {
      if (
        error instanceof ApiError &&
        error.status === 429 &&
        error.errorCode === "retry_too_early" &&
        error.retryAfterSeconds !== undefined &&
        (sameQuery(search.data, submitted) || sameQuery(previous.data, submitted))
      ) {
        const receivedAt = Date.now();
        setNow(receivedAt);
        setRetry({ searchId: id, deadline: receivedAt + error.retryAfterSeconds * 1000 });
      }
    },
  });
  const failureSeconds = search.data?.failure?.retry_after_seconds ?? 0;
  const serverDeadline = retry?.searchId === id ? retry.deadline : 0;
  const failureRemaining = Math.min(
    failureSeconds,
    Math.ceil((search.dataUpdatedAt + failureSeconds * 1000 - now) / 1000),
  );
  const remaining = Math.max(0, failureRemaining, Math.ceil((serverDeadline - now) / 1000));
  const waiting = remaining > 0;
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      window.clearInterval(timer);
    };
  }, [waiting]);
  const error = create.error;
  const regionRejection =
    error instanceof ApiError &&
    error.status === 422 &&
    error.errorCode === "validation_error" &&
    error.message === REGION_SELECTION_ERROR
      ? error.message
      : "";
  const retryLimited =
    serverDeadline > 0 && error instanceof ApiError && error.errorCode === "retry_too_early";
  const start: (values: SearchCreate) => void = create.mutate;
  return { id, search, previous, create, regionRejection, retryLimited, remaining, start, regions };
}
