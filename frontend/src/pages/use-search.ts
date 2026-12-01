import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router";
import { searchSchema } from "../lib/schemas";
import { createSearch, getSearch } from "../services/search";
import type { SearchCreate } from "../services/search";

/** Управляет загрузкой, обновлением и повтором поиска. */
export function useSearch(key: string) {
  const [params, setParams] = useSearchParams();
  const id = params.get("search");
  const cache = useQueryClient();
  const [validation, setValidation] = useState("");
  const [now, setNow] = useState(() => Date.now());
  const search = useQuery({
    queryKey: ["search", id, key],
    queryFn: ({ signal }) => getSearch(id ?? "", signal),
    enabled: Boolean(id && key),
    refetchInterval: (query) => (query.state.data?.status === "running" ? 2000 : false),
    retry: false,
  });
  const previous = useQuery({
    queryKey: ["search", search.data?.previous_search_id, key],
    queryFn: ({ signal }) => getSearch(search.data?.previous_search_id ?? "", signal),
    enabled: Boolean(key && search.data?.status === "failed" && search.data.previous_search_id),
    retry: false,
  });
  const create = useMutation({
    mutationFn: createSearch,
    onSuccess: (next) => {
      cache.setQueryData(["search", next.id, key], next);
      setParams({ search: next.id });
    },
  });
  useEffect(() => {
    if (search.data?.status !== "failed" || !search.data.failure?.retryable) return;
    const timer = window.setInterval(() => {
      setNow(Date.now());
    }, 1000);
    return () => {
      window.clearInterval(timer);
    };
  }, [search.data]);
  const remaining = Math.max(
    0,
    Math.min(
      search.data?.failure?.retry_after_seconds ?? 0,
      Math.ceil(
        (search.dataUpdatedAt + (search.data?.failure?.retry_after_seconds ?? 0) * 1000 - now) /
          1000,
      ),
    ),
  );
  function start(values: SearchCreate) {
    const parsed = searchSchema.safeParse(values);
    if (!parsed.success) {
      setValidation(parsed.error.issues.map((issue) => issue.message).join(". "));
      return;
    }
    setValidation("");
    create.mutate({ ...parsed.data, refresh: values.refresh });
  }
  return { id, search, previous, create, validation, remaining, start };
}
