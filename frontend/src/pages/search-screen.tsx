import { Button, Glass, Input, Progress, SegmentedControl, Switch } from "glisse";
import { SupplierTable } from "../components/supplier-table";
import { useState } from "react";
import { SupplierCard } from "../components/supplier-card";
import type { Search, SearchCreate } from "../services/search";
import { useSearch } from "./use-search";

const examples = [
  ["говядина охлаждённая", "Екатеринбург"],
  ["замороженные полуфабрикаты", "Казань"],
  ["упаковка для доставки еды", "Москва"],
] as const;

function SearchForm({
  start,
  validation,
  pending,
  authorized,
}: {
  start: (values: SearchCreate) => void;
  validation: string;
  pending: boolean;
  authorized: boolean;
}) {
  const [category, setCategory] = useState("");
  const [region, setRegion] = useState("");
  return (
    <>
      <Glass variant="regular" className="rounded-2xl p-5">
        <form
          className="grid min-w-0 gap-4"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            start({ category, region, refresh: false });
          }}
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <label className="grid min-w-0 gap-2">
              Категория
              <Input
                value={category}
                onValueChange={setCategory}
                placeholder="Например, говядина"
              />
            </label>
            <label className="grid min-w-0 gap-2">
              Город или регион
              <Input value={region} onValueChange={setRegion} placeholder="Например, Казань" />
            </label>
          </div>
          {validation ? <p role="alert">{validation}</p> : null}
          <div>
            <Button type="submit" variant="filled" loading={pending}>
              Найти поставщиков
            </Button>
          </div>
        </form>
      </Glass>
      <div className="flex flex-wrap gap-2" aria-label="Примеры поиска">
        {examples.map(([exampleCategory, exampleRegion]) => (
          <Button
            className="max-w-full whitespace-normal"
            key={exampleCategory}
            disabled={pending || !authorized}
            onClick={() => {
              setCategory(exampleCategory);
              setRegion(exampleRegion);
              start({ category: exampleCategory, region: exampleRegion, refresh: false });
            }}
          >
            {exampleCategory} / {exampleRegion}
          </Button>
        ))}
      </div>
    </>
  );
}

function ViewSelector({ view, onChange }: { view: string; onChange: (view: string) => void }) {
  return (
    <SegmentedControl
      aria-label="Вид выдачи"
      value={view}
      onValueChange={onChange}
      items={[
        { value: "cards", label: "Карточки" },
        { value: "table", label: "Таблица" },
      ]}
    />
  );
}

function SupplierList({ search }: { search: Search }) {
  const [view, setView] = useState("cards");
  const [filters, setFilters] = useState({
    region: false,
    price: false,
    minOrder: false,
    documents: false,
  });
  const visible = search.suppliers.filter(
    (supplier) =>
      (!filters.region ||
        supplier.region_match === "in_region" ||
        supplier.region_match === "delivers") &&
      (!filters.price || supplier.price !== null) &&
      (!filters.minOrder || supplier.min_order !== null) &&
      (!filters.documents || supplier.documents !== null),
  );
  return (
    <>
      {search.suppliers.length > 0 ? (
        <div className="flex flex-wrap gap-4" aria-label="Фильтры">
          {(
            [
              ["region", "В моём регионе"],
              ["price", "Есть цена"],
              ["minOrder", "Есть мин. заказ"],
              ["documents", "Есть документы"],
            ] as const
          ).map(([key, label]) => (
            <label key={key} className="flex items-center gap-2">
              <Switch
                aria-label={label}
                checked={filters[key]}
                onCheckedChange={(checked) => {
                  setFilters((current) => ({ ...current, [key]: checked }));
                }}
              />
              {label}
            </label>
          ))}
        </div>
      ) : null}
      {search.suppliers.length > 0 ? (
        <p>
          Показано {visible.length} из {search.suppliers.length}
        </p>
      ) : null}
      {search.suppliers.length > 0 && visible.length === 0 ? (
        <div>
          <p>Под фильтры никто не подошёл.</p>
          <Button
            onClick={() => {
              setFilters({ region: false, price: false, minOrder: false, documents: false });
            }}
          >
            Сбросить фильтры
          </Button>
        </div>
      ) : null}
      {search.suppliers.length > 0 ? <ViewSelector view={view} onChange={setView} /> : null}
      {view === "table" ? (
        <SupplierTable suppliers={visible} />
      ) : (
        <div className="grid gap-4">
          {visible.map((supplier) => (
            <SupplierCard key={supplier.domain} supplier={supplier} />
          ))}
        </div>
      )}
    </>
  );
}

function SearchResult({ search }: { search: Search }) {
  const progress = search.progress;
  return (
    <section className="min-w-0 space-y-4" aria-label="Результаты поиска">
      {search.status === "running" ? (
        <div>
          <p>
            Обработано {progress.sites_processed} из {progress.sites_total} сайтов
          </p>
          <Progress
            aria-label="Прогресс поиска"
            value={progress.sites_processed}
            max={Math.max(progress.sites_total, 1)}
          />
        </div>
      ) : null}
      {search.finished_at ? (
        <p>Дата результата: {new Date(search.finished_at).toLocaleString("ru-RU")}</p>
      ) : null}
      <p>
        Найдено {progress.suppliers_found} поставщиков из {progress.sites_total} сайтов,{" "}
        {progress.not_suppliers} отсеяно, {progress.failed_sites} не удалось обработать
      </p>
      {search.status === "done" && search.suppliers.length === 0 ? (
        <p>Поставщики не найдены. Измените формулировку или регион.</p>
      ) : null}
      <SupplierList search={search} />
    </section>
  );
}

function SearchOutput({
  state,
  authorized,
}: {
  state: ReturnType<typeof useSearch>;
  authorized: boolean;
}) {
  const current = state.search.data;
  const error = state.create.error ?? state.search.error;
  return (
    <>
      {error ? (
        <p role="alert">
          {error instanceof Error
            ? error.message
            : "Не удалось выполнить запрос. Попробуйте ещё раз."}
        </p>
      ) : null}
      {state.search.isLoading && state.id && authorized ? <p>Загружаем результат…</p> : null}
      {current?.status === "failed" ? (
        <div role="alert">
          <p>
            {current.failure?.retryable
              ? "Не удалось выполнить поиск."
              : "Сервис временно недоступен."}
          </p>
          {current.failure?.retryable ? (
            <Button
              disabled={state.remaining > 0 || state.create.isPending}
              onClick={() => {
                state.start({ category: current.category, region: current.region, refresh: false });
              }}
            >
              {state.remaining > 0 ? `Повторить через ${String(state.remaining)} с` : "Повторить"}
            </Button>
          ) : null}
        </div>
      ) : null}
      {current ? (
        <>
          <SearchResult search={current} />
          {current.can_refresh ? (
            <Button
              disabled={state.create.isPending}
              onClick={() => {
                state.start({ category: current.category, region: current.region, refresh: true });
              }}
            >
              Обновить
            </Button>
          ) : null}
        </>
      ) : null}
      {state.previous.data ? (
        <section>
          <h2 className="mb-4 text-xl font-semibold">Прошлый результат</h2>
          <SearchResult search={state.previous.data} />
        </section>
      ) : state.previous.isError ? (
        <p role="alert">Не удалось загрузить прошлый результат.</p>
      ) : null}
    </>
  );
}

/** Экран входа и поиска поставщиков. */
export function SearchScreen({ accessKey }: { accessKey: string }) {
  const state = useSearch(accessKey);
  return (
    <>
      <main className="mx-auto grid max-w-5xl gap-6 px-4 py-8">
        <div>
          <h1 className="text-3xl font-semibold">Найдите поставщиков</h1>
          <p className="mt-2">Категория и регион помогут найти подходящие компании.</p>
        </div>
        <SearchForm
          start={state.start}
          validation={state.validation}
          pending={state.create.isPending}
          authorized={Boolean(accessKey)}
        />
        <SearchOutput state={state} authorized={Boolean(accessKey)} />
      </main>
    </>
  );
}
