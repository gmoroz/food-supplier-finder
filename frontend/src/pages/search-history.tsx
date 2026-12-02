import { useQuery } from "@tanstack/react-query";
import { useSearchParams } from "react-router";
import { Button } from "../components/ui/button";
import { getSearchHistory } from "../services/search";
import { formatRussianCount } from "../lib/supplier-format";

/** Показывает историю поисков текущего ключа. */
export function SearchHistory({ accessKey }: { accessKey: string }) {
  const [, setParams] = useSearchParams();
  const history = useQuery({
    queryKey: ["search-history", accessKey],
    queryFn: ({ signal }) => getSearchHistory(signal),
    enabled: Boolean(accessKey),
    retry: false,
  });
  const entries = history.isError ? [] : (history.data ?? []);
  if (entries.length === 0) return null;
  return (
    <section aria-label="Недавние поиски" className="space-y-2">
      <h2 className="text-sm font-semibold">Недавние поиски</h2>
      <div className="flex flex-wrap gap-2">
        {entries.slice(0, 8).map((entry) => (
          <Button
            key={entry.id}
            type="button"
            variant="outline"
            className="h-auto max-w-full whitespace-normal py-2 text-left"
            onClick={() => {
              setParams({ search: entry.id });
            }}
          >
            <span>
              {entry.category} / {entry.region} ·{" "}
              {entry.status === "running"
                ? "идёт поиск"
                : entry.status === "failed"
                  ? entry.failure_reason === "no_candidates"
                    ? "ничего не нашли"
                    : "не удался"
                  : formatRussianCount(
                      entry.suppliers_found,
                      "поставщик",
                      "поставщика",
                      "поставщиков",
                    )}{" "}
              · {new Date(entry.requested_at).toLocaleDateString("ru-RU")}
            </span>
          </Button>
        ))}
      </div>
    </section>
  );
}
