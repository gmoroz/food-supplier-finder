import { useState } from "react";
import type { Fact, Supplier } from "../services/search";
import { formatLegalName, formatPhone } from "../lib/supplier-format";
import { ShortlistToggle, SupplierNote } from "./supplier-actions";
import { Button } from "./ui/button";
import { Badge } from "./ui/badge";
import {
  FactValue,
  ScoreBreakdown,
  SupplierRegionLabel,
  SupplierTypeLabel,
} from "./supplier-display";

const matches = {
  yes: "Соответствует категории",
  partial: "Частично соответствует категории",
  no: "Не соответствует категории",
};

function FactRow({
  label,
  fact,
  supplierName,
}: {
  label: string;
  fact: Fact | null;
  supplierName: string;
}) {
  return (
    <div>
      <dt className="font-medium">{label}</dt>
      <dd className="wrap-anywhere">
        <FactValue fact={fact} label={label} supplierName={supplierName} />
      </dd>
    </div>
  );
}

function contactCount(count: number, forms: [string, string, string]) {
  const lastTwo = count % 100;
  const last = count % 10;
  const form =
    lastTwo >= 11 && lastTwo <= 14
      ? forms[2]
      : last === 1
        ? forms[0]
        : last >= 2 && last <= 4
          ? forms[1]
          : forms[2];
  return `${String(count)} ${form}`;
}

function SupplierContacts({ supplier }: { supplier: Supplier }) {
  const [contactsExpanded, setContactsExpanded] = useState(false);
  return (
    <section className="grid gap-2 border-t border-border pt-4" aria-label="Контакты">
      <h4 className="font-semibold">Контакты</h4>
      <div className="grid gap-3 md:grid-cols-2" role="group" aria-label="Телефоны и почта">
        <div className="grid content-start gap-1">
          <h5 className="text-sm font-medium">Телефоны</h5>
          {(contactsExpanded ? supplier.phones : supplier.phones.slice(0, 1)).map((phone) => (
            <a
              className="w-fit wrap-anywhere text-primary underline underline-offset-2"
              key={phone}
              href={`tel:${phone}`}
            >
              {formatPhone(phone)}
            </a>
          ))}
        </div>
        <div className="grid content-start gap-1">
          <h5 className="text-sm font-medium">Почта</h5>
          {(contactsExpanded ? supplier.emails : supplier.emails.slice(0, 1)).map((email) => (
            <a
              className="w-fit wrap-anywhere text-primary underline underline-offset-2"
              key={email}
              href={`mailto:${email}`}
            >
              {email}
            </a>
          ))}
        </div>
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1">
        <a
          className="w-fit wrap-anywhere text-primary underline underline-offset-2"
          href={supplier.site_url}
          target="_blank"
          rel="noreferrer"
        >
          Сайт
        </a>
        <a
          className="w-fit wrap-anywhere text-primary underline underline-offset-2"
          href={supplier.source_url}
          target="_blank"
          rel="noreferrer"
        >
          Где нашли
        </a>
      </div>
      {supplier.phones.length > 1 || supplier.emails.length > 1 ? (
        <Button
          type="button"
          variant="outline"
          className="justify-self-start whitespace-normal text-left"
          aria-expanded={contactsExpanded}
          onClick={() => {
            setContactsExpanded((expanded) => !expanded);
          }}
        >
          {contactsExpanded
            ? "Скрыть контакты"
            : `Все контакты: ${[supplier.phones.length ? contactCount(supplier.phones.length, ["телефон", "телефона", "телефонов"]) : "", supplier.emails.length ? contactCount(supplier.emails.length, ["почта", "почты", "почт"]) : ""].filter(Boolean).join(", ")}`}
        </Button>
      ) : null}
    </section>
  );
}

function LegalDetails({ supplier }: { supplier: Supplier }) {
  const legal = supplier.legal;
  return (
    <p>
      {legal ? (
        <>
          ИНН {legal.inn} ·{" "}
          {legal.status === "check_failed"
            ? "не удалось проверить"
            : legal.status === "active"
              ? "действует"
              : "не действует"}
          {legal.legal_name ? (
            <span title={legal.legal_name}> · {formatLegalName(legal.legal_name)}</span>
          ) : null}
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
  const terms: [string, Fact | null][] = [
    ["Цена", supplier.price],
    ["Минимальный заказ", supplier.min_order],
    ["Доставка", supplier.delivery],
  ];
  const details: [string, Fact | null][] = [
    ["Поставляет", supplier.offering],
    ["Город", supplier.city],
    ["Регион работы", supplier.work_region],
    ["Адрес", supplier.address],
    ["Документы", supplier.documents],
  ];
  return (
    <article className="grid min-w-0 gap-4 rounded-xl border border-border bg-card p-4 text-card-foreground sm:p-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words text-xl font-semibold">{supplier.name}</h3>
          <p className="mt-1 text-sm text-muted-foreground">
            <SupplierTypeLabel supplierType={supplier.supplier_type} /> ·{" "}
            <SupplierRegionLabel regionMatch={supplier.region_match} /> ·{" "}
            {matches[supplier.category_match]}
          </p>
        </div>
        <div className="grid gap-2">
          <Badge>Рейтинг: {supplier.score.total} / 100</Badge>
          <ShortlistToggle supplier={supplier} />
        </div>
      </div>
      <p className="text-muted-foreground">{supplier.score.why}</p>
      <details className="text-sm">
        <summary className="cursor-pointer">Разбивка рейтинга</summary>
        <dl>
          <ScoreBreakdown score={supplier.score} />
        </dl>
      </details>
      {(
        [
          ["Ключевые условия", terms, "sm:grid-cols-3"],
          ["Что поставляет и где работает", details, "sm:grid-cols-2"],
        ] as const
      ).map(([title, fields, columns]) => (
        <section key={title} className="grid gap-3 border-t border-border pt-4">
          <h4 className="font-semibold">{title}</h4>
          <dl className={`grid gap-3 ${columns}`}>
            {fields.map(([label, fact]) => (
              <FactRow key={label} label={label} fact={fact} supplierName={supplier.name} />
            ))}
          </dl>
        </section>
      ))}
      <SupplierContacts supplier={supplier} />
      <section aria-label="Юрлицо" className="grid gap-2 border-t border-border pt-4">
        <h4 className="font-semibold">Юрлицо</h4>
        <LegalDetails supplier={supplier} />
      </section>
      <div className="grid gap-2 border-t border-border pt-4">
        <SupplierNote supplier={supplier} compact />
      </div>
    </article>
  );
}
