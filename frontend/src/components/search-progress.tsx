import { Progress } from "./ui/progress";
import { formatRussianCount } from "../lib/supplier-format";
import type { Search } from "../services/search";

/** Прогресс и итог поиска: обработанные сайты, дата результата и счётчики поставщиков. */
export function SearchProgress({ search }: { search: Search }) {
  const progress = search.progress;
  // До выдачи источников счётчики нулевые: «0 из 0 сайтов» выглядит как сбой, а не как начало поиска.
  if (search.status === "running" && progress.sites_total === 0) {
    return <p>Ищем сайты поставщиков…</p>;
  }
  return (
    <>
      {search.status === "running" ? (
        <div>
          <p>
            Обработано {progress.sites_processed} из{" "}
            {formatRussianCount(progress.sites_total, "сайта", "сайтов", "сайтов")}
          </p>
          <Progress
            aria-label="Прогресс поиска"
            value={progress.sites_processed}
            max={progress.sites_total}
          />
        </div>
      ) : null}
      {search.finished_at ? (
        <p>Дата результата: {new Date(search.finished_at).toLocaleString("ru-RU")}</p>
      ) : null}
      <p>
        Найдено{" "}
        {formatRussianCount(progress.suppliers_found, "поставщик", "поставщика", "поставщиков")} из{" "}
        {formatRussianCount(progress.sites_total, "сайта", "сайтов", "сайтов")},{" "}
        {progress.not_suppliers} отсеяно, {progress.failed_sites} не удалось обработать
      </p>
    </>
  );
}
