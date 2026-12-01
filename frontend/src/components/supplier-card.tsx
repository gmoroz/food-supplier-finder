import type { Fact, Supplier } from "../services/search";
import { ShortlistToggle, SupplierNote } from "./supplier-actions";

const types = {
  manufacturer: "Производитель",
  distributor: "Дистрибьютор",
  wholesaler: "Оптовая компания",
  unknown: "Тип не указан",
};
const regions = {
  in_region: "В регионе",
  delivers: "Доставляет в регион",
  other_region: "Другой регион",
  unknown: "Регион не указан",
};
const matches = {
  yes: "Соответствует категории",
  partial: "Частично соответствует категории",
  no: "Не соответствует категории",
};
const scoreLabels = [
  ["relevance", "Релевантность"],
  ["region", "Регион"],
  ["contacts", "Контакты"],
  ["terms", "Условия"],
  ["legal", "Юрлицо"],
  ["documents", "Документы"],
] as const;

function FactRow({ label, fact }: { label: string; fact: Fact | null }) {
  return (
    <div>
      <dt className="font-medium">{label}</dt>
      <dd className="break-words">
        {fact ? (
          <a className="underline" href={fact.source_url} target="_blank" rel="noreferrer">
            {fact.value}
          </a>
        ) : (
          "не нашли на сайте — уточните у поставщика"
        )}
      </dd>
    </div>
  );
}

function LegalDetails({ supplier }: { supplier: Supplier }) {
  const legal = supplier.legal;
  return (
    <p className="mt-4">
      {legal ? (
        <>
          ИНН {legal.inn} ·{" "}
          {legal.status === "check_failed"
            ? "не удалось проверить"
            : legal.status === "active"
              ? "действует"
              : "не действует"}
          {legal.legal_name ? ` · ${legal.legal_name}` : ""}
          {legal.registered_on ? ` · с ${legal.registered_on.slice(0, 4)} года` : ""}
        </>
      ) : (
        "ИНН на сайте не указан"
      )}
    </p>
  );
}

/** Показывает сведения поставщика и ссылки на подтверждения. */
export function SupplierCard({ supplier }: { supplier: Supplier }) {
  const facts: [string, Fact | null][] = [
    ["Поставляет", supplier.offering],
    ["Город", supplier.city],
    ["Адрес", supplier.address],
    ["Регион работы", supplier.work_region],
    ["Минимальный заказ", supplier.min_order],
    ["Цена", supplier.price],
    ["Доставка", supplier.delivery],
    ["Документы", supplier.documents],
  ];
  return (
    <article className="min-w-0 rounded-2xl border border-border bg-card/90 p-5 text-card-foreground shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words text-xl font-semibold">{supplier.name}</h3>
          <p>
            {types[supplier.supplier_type]} · {regions[supplier.region_match]} ·{" "}
            {matches[supplier.category_match]}
          </p>
        </div>
        <strong>Рейтинг: {supplier.score.total} / 100</strong>
      </div>
      <p className="my-3">{supplier.score.why}</p>
      <details className="mb-4">
        <summary className="cursor-pointer">Разбивка рейтинга</summary>
        <dl>
          {scoreLabels.map(([key, label]) => (
            <div key={key}>
              {label}: {supplier.score[key]}
            </div>
          ))}
        </dl>
      </details>
      <dl className="grid gap-3 sm:grid-cols-2">
        {facts.map(([label, fact]) => (
          <FactRow key={label} label={label} fact={fact} />
        ))}
      </dl>
      <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 break-all">
        {supplier.phones.map((phone) => (
          <a className="underline" key={phone} href={`tel:${phone}`}>
            {phone}
          </a>
        ))}
        {supplier.emails.map((email) => (
          <a className="underline" key={email} href={`mailto:${email}`}>
            {email}
          </a>
        ))}
        <a className="underline" href={supplier.site_url} target="_blank" rel="noreferrer">
          Сайт
        </a>
        <a className="underline" href={supplier.source_url} target="_blank" rel="noreferrer">
          Источник
        </a>
      </div>
      <div className="mt-4 grid gap-4">
        <ShortlistToggle supplier={supplier} />
        <SupplierNote supplier={supplier} />
      </div>
      <LegalDetails supplier={supplier} />
    </article>
  );
}
