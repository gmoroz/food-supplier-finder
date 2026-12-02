import type { ReactNode } from "react";
import { Alert } from "./ui/alert";
import type { Search } from "../services/search";

const sourceNames: Record<Search["unavailable_sources"][number], string> = {
  yandex: "Яндекс Поиск",
  productcenter: "ProductCenter",
};

/** Показывает причину неудачи поиска и дополнительное действие. */
export function SearchFailureAlert({ search, children }: { search: Search; children: ReactNode }) {
  const noCandidates = search.failure?.reason === "no_candidates";
  return (
    <Alert variant={noCandidates ? undefined : "destructive"} className="gap-2">
      <p>
        {noCandidates
          ? search.unavailable_sources.length > 0
            ? `Поставщиков не нашли, потому что ${search.unavailable_sources.length === 1 ? "источник не ответил" : "источники не ответили"}: ${search.unavailable_sources.map((source) => sourceNames[source]).join(", ")}.`
            : "По этому запросу поставщиков не нашли. Измените формулировку категории или выберите соседний регион."
          : search.failure?.retryable
            ? "Не удалось выполнить поиск."
            : "Сервис временно недоступен."}
      </p>
      {children}
    </Alert>
  );
}
