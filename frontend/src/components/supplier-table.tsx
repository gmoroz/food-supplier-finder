import { Card } from "./ui/card";
import type { Supplier } from "../services/search";
import { ShortlistToggle, SupplierNote } from "./supplier-actions";
import { FactValue, SupplierRegionLabel, SupplierTypeLabel } from "./supplier-display";
import { Table } from "./ui/table";

function SupplierRow({ supplier, notes }: { supplier: Supplier; notes: boolean }) {
  const facts = [
    ["Минимальный заказ", supplier.min_order],
    ["Цена", supplier.price],
    ["Доставка", supplier.delivery],
    ["Документы", supplier.documents],
  ] as const;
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
      {facts.map(([key, fact]) => (
        <td className="p-2" key={key}>
          <FactValue fact={fact} label={key} supplierName={supplier.name} />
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
    </Card>
  );
}
