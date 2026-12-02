import { Card } from "./ui/card";
import type { Supplier } from "../services/search";
import { ShortlistToggle, SupplierNote } from "./supplier-actions";
import { FactValue, SupplierRegionLabel, SupplierTypeLabel } from "./supplier-display";
import { Table } from "./ui/table";

// Одна запись задаёт и заголовок, и ячейку: колонки условий не разъедутся.
const factColumns = [
  ["Минимальный заказ", "min_order"],
  ["Цена", "price"],
  ["Доставка", "delivery"],
  ["Документы", "documents"],
] as const;

function SupplierRow({ supplier, notes }: { supplier: Supplier; notes: boolean }) {
  return (
    <tr>
      <td className="p-2">
        <a
          className="block text-primary underline underline-offset-2"
          href={supplier.site_url}
          target="_blank"
          rel="noreferrer"
        >
          {supplier.name}
        </a>
      </td>
      <td className="p-2">{supplier.score.total}</td>
      <td className="p-2">
        <SupplierTypeLabel supplierType={supplier.supplier_type} />
      </td>
      <td className="p-2">
        <SupplierRegionLabel regionMatch={supplier.region_match} />
      </td>
      {factColumns.map(([label, field]) => (
        <td className="p-2" key={field}>
          <FactValue fact={supplier[field]} label={label} supplierName={supplier.name} />
        </td>
      ))}
      <td className="p-2">
        {supplier.phones.map((phone) => (
          <a
            className="block text-primary underline underline-offset-2"
            key={phone}
            href={`tel:${phone}`}
          >
            {phone}
          </a>
        ))}
      </td>
      <td className="p-2">
        {supplier.emails.map((email) => (
          <a
            className="block text-primary underline underline-offset-2"
            key={email}
            href={`mailto:${email}`}
          >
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
    <Card className="p-4">
      <div className="max-w-full overflow-x-auto">
        <Table>
          <thead>
            <tr>
              {[
                "Поставщик",
                "Рейтинг",
                "Тип",
                "Регион",
                ...factColumns.map(([label]) => label),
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
    </Card>
  );
}
