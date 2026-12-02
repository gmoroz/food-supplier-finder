import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { SupplierCard } from "../components/supplier-card";
import { SupplierTable } from "../components/supplier-table";
import { SupplierViewSelector, type SupplierView } from "../components/supplier-view-selector";
import { useState } from "react";
import { getShortlist } from "../services/search";

/** Показывает сохранённых поставщиков. */
export function ShortlistPage({ accessKey }: { accessKey: string }) {
  const [view, setView] = useState<SupplierView>("cards");
  const shortlist = useQuery({
    queryKey: ["shortlist", accessKey],
    queryFn: ({ signal }) => getShortlist(signal),
    enabled: Boolean(accessKey),
    retry: false,
  });
  return (
    <main className="mx-auto grid max-w-5xl min-w-0 gap-4 px-4 py-8">
      <h1 className="text-3xl font-semibold">Шорт-лист</h1>
      {shortlist.isLoading && accessKey ? <p>Загружаем шорт-лист…</p> : null}
      {shortlist.isError ? <p role="alert">{shortlist.error.message}</p> : null}
      {shortlist.data?.length === 0 ? (
        <p>
          Шорт-лист пуст. Отметьте поставщика в{" "}
          <Link className="underline" to="/">
            поиске
          </Link>
          .
        </p>
      ) : null}
      {shortlist.data?.length ? (
        <>
          <SupplierViewSelector view={view} onChange={setView} />
          {view === "table" ? (
            <SupplierTable suppliers={shortlist.data} notes />
          ) : (
            shortlist.data.map((supplier) => (
              <SupplierCard key={supplier.domain} supplier={supplier} />
            ))
          )}
        </>
      ) : null}
    </main>
  );
}
