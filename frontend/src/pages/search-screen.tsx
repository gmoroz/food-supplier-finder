import { Button, Glass, Input, Progress, Toolbar, ToolbarTitle } from "glisse";
import { useState } from "react";
import { AccessModal } from "../components/access";
import { useAccess } from "../components/use-access";
import { SupplierCard } from "../components/supplier-card";
import type { Search, SearchCreate } from "../services/search";
import { useSearch } from "./use-search";
import { HomePage } from "./home-page";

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

function SearchResult({ search }: { search: Search }) {
  const progress = search.progress;
  return (
    <section className="space-y-4" aria-label="Результаты поиска">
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
      <div className="grid gap-4">
        {search.suppliers.map((supplier) => (
          <SupplierCard key={supplier.domain} supplier={supplier} />
        ))}
      </div>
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
export function SearchScreen() {
  const access = useAccess();
  const state = useSearch(access.key);
  const [showHealth, setShowHealth] = useState(false);
  return (
    <>
      <div
        data-glisse-backdrop=""
        className="pointer-events-none fixed inset-0 -z-10 bg-gradient-to-br from-stone-100 via-slate-200 to-teal-100 dark:from-slate-950 dark:via-slate-800 dark:to-teal-950"
      />
      <header className="mx-auto max-w-5xl px-4 pt-5">
        <Toolbar
          aria-label="Шапка"
          items={[
            <ToolbarTitle key="title" title="Поставщики" subtitle="Поиск для ресторанов" />,
            "spacer",
            ...(access.key ? [[{ label: "Выйти", onSelect: access.logout }]] : []),
          ]}
        />
      </header>
      <main className="mx-auto grid max-w-5xl gap-6 px-4 py-8">
        <div>
          <h1 className="text-3xl font-semibold">Найдите поставщиков</h1>
          <p className="mt-2">Категория и регион помогут найти подходящие компании.</p>
        </div>
        <SearchForm
          start={state.start}
          validation={state.validation}
          pending={state.create.isPending}
          authorized={Boolean(access.key)}
        />
        <SearchOutput state={state} authorized={Boolean(access.key)} />
        <details
          onToggle={(event) => {
            setShowHealth(event.currentTarget.open);
          }}
        >
          <summary>Состояние сервера</summary>
          {showHealth ? <HomePage /> : null}
        </details>
      </main>
      <AccessModal access={access} />
    </>
  );
}
