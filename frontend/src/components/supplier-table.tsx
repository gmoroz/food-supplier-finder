import { Glass } from "glisse";
import type { Fact, Supplier } from "../services/search";
import { ShortlistToggle, SupplierNote } from "./supplier-actions";
import { Table } from "./ui/table";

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
function FactValue({ fact }: { fact: Fact | null }) {
  return fact ? (
    <a className="underline" href={fact.source_url} target="_blank" rel="noreferrer">
      {fact.value}
    </a>
  ) : (
    "не нашли на сайте — уточните у поставщика"
  );
}

function SupplierRow({ supplier, notes }: { supplier: Supplier; notes: boolean }) {
  const facts = [
    ["min_order", supplier.min_order],
    ["price", supplier.price],
    ["delivery", supplier.delivery],
    ["documents", supplier.documents],
  ] as const;
  return (
    <tr>
      <td className="p-2">
        <a className="underline" href={supplier.site_url} target="_blank" rel="noreferrer">
          {supplier.name}
        </a>
      </td>
      <td className="p-2">{supplier.score.total}</td>
      <td className="p-2">{types[supplier.supplier_type]}</td>
      <td className="p-2">{regions[supplier.region_match]}</td>
      {facts.map(([key, fact]) => (
        <td className="p-2" key={key}>
          <FactValue fact={fact} />
        </td>
      ))}
      <td className="p-2">
        {supplier.phones.map((phone) => (
          <a className="block underline" key={phone} href={`tel:${phone}`}>
            {phone}
          </a>
        ))}
      </td>
      <td className="p-2">
        {supplier.emails.map((email) => (
          <a className="block underline" key={email} href={`mailto:${email}`}>
            {email}
          </a>
        ))}
      </td>
      <td className="p-2">
        <ShortlistToggle supplier={supplier} />
      </td>
      {notes ? (
        <td className="min-w-64 p-2">
          <SupplierNote supplier={supplier} />
        </td>
      ) : null}
    </tr>
  );
}

/** Сравнивает поставщиков по условиям и контактам. */
export function SupplierTable({
  suppliers,
  notes = false,
}: {
  suppliers: Supplier[];
  notes?: boolean;
}) {
  return (
    <Glass variant="regular" className="min-w-0 rounded-2xl p-4">
      <div className="max-w-full overflow-x-auto">
        <Table>
          <thead>
            <tr>
              {[
                "Поставщик",
                "Рейтинг",
                "Тип",
                "Регион",
                "Минимальный заказ",
                "Цена",
                "Доставка",
                "Документы",
                "Телефон",
                "Почта",
                "Шорт-лист",
                ...(notes ? ["Заметка"] : []),
              ].map((heading) => (
                <th className="p-2" key={heading}>
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {suppliers.map((supplier) => (
              <SupplierRow key={supplier.domain} supplier={supplier} notes={notes} />
            ))}
          </tbody>
        </Table>
      </div>
    </Glass>
  );
}
