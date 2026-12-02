import { Button } from "../components/ui/button";
import { Card } from "../components/ui/card";
import { Input } from "../components/ui/input";
import { Progress } from "../components/ui/progress";
import { Switch } from "../components/ui/switch";
import { Alert } from "../components/ui/alert";
import { SupplierTable } from "../components/supplier-table";
import { useState } from "react";
import { SupplierCard } from "../components/supplier-card";
import { RegionCombobox } from "../components/region-combobox";
import { SupplierViewSelector, type SupplierView } from "../components/supplier-view-selector";
import { findRegion, REGION_SELECTION_ERROR } from "../lib/regions";
import { searchSchema } from "../lib/schemas";
import type { Search } from "../services/search";
import { z } from "zod";
import { useSearch } from "./use-search";
import { SearchHistory } from "./search-history";
import { SearchFailureAlert } from "../components/search-failure-alert";
import { formatRussianCount } from "../lib/supplier-format";

const examples = [
  ["говядина охлаждённая", "Екатеринбург"],
  ["замороженные полуфабрикаты", "Казань"],
  ["упаковка для доставки еды", "Москва"],
] as const;

function SearchExamples({
  disabled,
  onSelect,
}: {
  disabled: boolean;
  onSelect: (category: string, region: string) => void;
}) {
  return (
    <div className="flex flex-wrap gap-2" aria-label="Примеры поиска">
      {examples.map(([category, region]) => (
        <Button
          type="button"
          variant="outline"
          className="h-auto min-h-8 max-w-full py-1 whitespace-normal"
          key={category}
          disabled={disabled}
          onClick={() => {
            onSelect(category, region);
          }}
        >
          {category} / {region}
        </Button>
      ))}
    </div>
  );
}

function RegionsError({ retry }: { retry: () => void }) {
  return (
    <Alert variant="destructive" className="gap-2">
      <p>Не удалось загрузить список регионов.</p>
      <Button className="w-fit" variant="outline" type="button" onClick={retry}>
        Повторить
      </Button>
    </Alert>
  );
}

function CategoryField({
  value,
  error,
  onChange,
}: {
  value: string;
  error: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="grid min-w-0 gap-2">
      <label className="text-sm font-medium" htmlFor="search-category">
        Категория
      </label>
      <Input
        id="search-category"
        value={value}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? "category-error" : undefined}
        onChange={(event) => {
          onChange(event.target.value);
        }}
        placeholder="Например, говядина"
      />
      {error ? (
        <p id="category-error" role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}

function SearchForm({ state }: { state: ReturnType<typeof useSearch> }) {
  const [category, setCategory] = useState("");
  const [region, setRegion] = useState("");
  const [categoryError, setCategoryError] = useState("");
  const [regionError, setRegionError] = useState("");
  const { regions, create, start } = state;
  const directory = regions.data ?? [];
  const pending = create.isPending;

  function submit(category: string, region: string) {
    const parsed = searchSchema.safeParse({ category, region });
    const errors = parsed.success ? undefined : z.treeifyError(parsed.error).properties;
    const match = findRegion(directory, region);
    setCategoryError(errors?.category?.errors[0] ?? "");
    const regionMessages = [match ? "" : REGION_SELECTION_ERROR, ...(errors?.region?.errors ?? [])];
    setRegionError(regionMessages.filter(Boolean).join(". "));
    if (!parsed.success || !match) return;
    setRegion(match.name);
    start({ ...parsed.data, region: match.name, refresh: false });
  }

  return (
    <>
      <Card className="p-4 sm:p-5">
        <form
          className="grid min-w-0 gap-4"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            create.reset();
            submit(category, region);
          }}
        >
          <div className="grid items-start gap-4 sm:grid-cols-2">
            <CategoryField
              value={category}
              error={categoryError}
              onChange={(value) => {
                setCategory(value);
                setCategoryError("");
              }}
            />
            <RegionCombobox
              regions={directory}
              disabled={!regions.data}
              value={region}
              onChange={(value) => {
                setRegion(value);
                setRegionError("");
                if (state.regionRejection) create.reset();
              }}
              error={regionError || state.regionRejection}
            />
          </div>
          {regions.isError ? (
            <RegionsError
              retry={() => {
                void regions.refetch();
              }}
            />
          ) : regions.isPending ? (
            <p role="status" className="text-sm text-muted-foreground">
              Загружаем справочник регионов…
            </p>
          ) : null}
          <Button className="w-fit" size="lg" type="submit" disabled={pending || !regions.data}>
            Найти поставщиков
          </Button>
        </form>
      </Card>
      <SearchExamples
        disabled={pending || !regions.data}
        onSelect={(category, region) => {
          setCategory(category);
          submit(category, region);
        }}
      />
    </>
  );
}

function SupplierList({ search }: { search: Search }) {
  const [view, setView] = useState<SupplierView>("cards");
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
      {search.suppliers.length > 0 ? <SupplierViewSelector view={view} onChange={setView} /> : null}
      {view === "table" ? (
        <SupplierTable suppliers={visible} />
      ) : (
        <div className="grid gap-4">
          {visible.map((supplier) => (
            <SupplierCard
              key={supplier.domain}
              supplier={supplier}
              category={search.category}
              region={search.region}
            />
          ))}
        </div>
      )}
    </>
  );
}

const sourceNames: Record<Search["unavailable_sources"][number], string> = {
  yandex: "Яндекс Поиск",
  productcenter: "ProductCenter",
};

function RetrySearch({
  search,
  state,
  label,
}: {
  search: Search;
  state: ReturnType<typeof useSearch>;
  label: string;
}) {
  return (
    <Button
      className="w-fit"
      variant="outline"
      disabled={state.remaining > 0 || state.create.isPending}
      onClick={() => {
        state.start({ category: search.category, region: search.region, refresh: false });
      }}
    >
      {state.remaining > 0 ? `Повторить через ${String(state.remaining)} с` : label}
    </Button>
  );
}

function isIncomplete(search: Search) {
  return search.status === "done" && search.unavailable_sources.length > 0;
}

function SearchResult({ search, state }: { search: Search; state: ReturnType<typeof useSearch> }) {
  const progress = search.progress;
  return (
    <section className="min-w-0 space-y-4" aria-label="Результаты поиска">
      {isIncomplete(search) ? (
        <Alert className="gap-2 border-input bg-muted p-4">
          <p className="font-medium">
            Результат неполный:{" "}
            {search.unavailable_sources.length === 1
              ? "не ответил источник"
              : "не ответили источники"}{" "}
            {search.unavailable_sources.map((source) => sourceNames[source]).join(", ")}
          </p>
          <RetrySearch search={search} state={state} label="Повторить поиск" />
        </Alert>
      ) : null}
      {search.status === "running" ? (
        <div>
          <p>
            Обработано {progress.sites_processed} из{" "}
            {formatRussianCount(progress.sites_total, "сайта", "сайтов", "сайтов")}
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
        Найдено{" "}
        {formatRussianCount(progress.suppliers_found, "поставщик", "поставщика", "поставщиков")} из{" "}
        {formatRussianCount(progress.sites_total, "сайта", "сайтов", "сайтов")},{" "}
        {progress.not_suppliers} отсеяно, {progress.failed_sites} не удалось обработать
      </p>
      {search.status === "done" && search.suppliers.length === 0 ? (
        <p>Поставщики не найдены. Измените формулировку или регион.</p>
      ) : null}
      <SupplierList search={search} />
    </section>
  );
}

function CurrentResult({
  current,
  state,
}: {
  current: Search;
  state: ReturnType<typeof useSearch>;
}) {
  return (
    <>
      {current.status === "failed" ? (
        <SearchFailureAlert search={current}>
          {current.failure?.retryable &&
          (current.failure.reason !== "no_candidates" || current.unavailable_sources.length > 0) ? (
            <RetrySearch search={current} state={state} label="Повторить" />
          ) : null}
        </SearchFailureAlert>
      ) : null}
      <SearchResult search={current} state={state} />
      {current.can_refresh && !isIncomplete(current) ? (
        <Button
          className="w-fit"
          disabled={state.create.isPending}
          onClick={() => {
            state.start({ category: current.category, region: current.region, refresh: true });
          }}
        >
          Обновить
        </Button>
      ) : null}
    </>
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
      {error && !state.regionRejection && !state.retryLimited ? (
        <p role="alert">
          {error instanceof Error
            ? error.message
            : "Не удалось выполнить запрос. Попробуйте ещё раз."}
        </p>
      ) : null}
      {state.search.isLoading && state.id && authorized ? <p>Загружаем результат…</p> : null}
      {current ? <CurrentResult current={current} state={state} /> : null}
      {state.previous.data ? (
        <section>
          <h2 className="mb-4 text-xl font-semibold">Прошлый результат</h2>
          <SearchResult search={state.previous.data} state={state} />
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
        <SearchForm state={state} />
        <SearchHistory accessKey={accessKey} />
        <SearchOutput state={state} authorized={Boolean(accessKey)} />
      </main>
    </>
  );
}
