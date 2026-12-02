import type { Cell, SheetData } from "write-excel-file/browser";
import type { Supplier } from "../services/search";
import {
  formatDeclarationsCount,
  formatDeclarationValidity,
  formatLegalName,
  formatPhone,
  legalStatuses,
  supplierTypes,
} from "./supplier-format";

// Excel не принимает строку длиннее 255 символов внутри формулы.
const FORMULA_TEXT_MAX_LENGTH = 255;

/** Кликабельная ссылка; слишком длинный для формулы адрес остаётся текстом. */
function linkCell(url: string): Cell {
  if (url.length > FORMULA_TEXT_MAX_LENGTH) {
    return url;
  }
  return { type: "Formula", value: `HYPERLINK("${url.replaceAll('"', '""')}")` };
}

/** Сводка по декларациям ЕАЭС в одну ячейку; null, когда реестр не проверяли (ИНН не найден). */
function declarationsText(declarations: Supplier["declarations"]): string | null {
  if (!declarations) return null;
  if (declarations.status === "not_found") return "Деклараций на этот ИНН в реестре нет";
  if (declarations.status === "check_failed") return "Реестр Росаккредитации не ответил";
  return [
    formatDeclarationsCount(declarations),
    ...declarations.latest.map(
      (declaration) =>
        `${declaration.number}, ${formatDeclarationValidity(declaration.valid_until)}`,
    ),
  ].join("\n");
}

/** Формирует строки листа из загруженного шорт-листа. */
export function shortlistSheet(suppliers: Supplier[]): SheetData {
  return [
    [
      "Название",
      "Юрлицо и ИНН",
      "Статус в ЕГРЮЛ",
      "Тип поставщика",
      "Что поставляет",
      "Город",
      "Адрес",
      "Регион работы",
      "Минимальный заказ",
      "Цена",
      "Доставка",
      "Документы",
      "Декларации ЕАЭС",
      "Телефоны",
      "Почты",
      "Сайт",
      "Где нашли",
      "Рейтинг",
      "Почему",
      "Заметка",
    ],
    ...suppliers.map((supplier) => [
      supplier.name,
      supplier.legal
        ? [
            supplier.legal.legal_name ? formatLegalName(supplier.legal.legal_name) : null,
            `ИНН ${supplier.legal.inn}`,
          ]
            .filter(Boolean)
            .join(" · ")
        : null,
      supplier.legal ? legalStatuses[supplier.legal.status] : null,
      supplierTypes[supplier.supplier_type],
      supplier.offering?.value,
      supplier.city?.value,
      supplier.address?.value,
      supplier.work_region?.value,
      supplier.min_order?.value,
      supplier.price?.value,
      supplier.delivery?.value,
      supplier.documents?.value,
      declarationsText(supplier.declarations),
      supplier.phones.map(formatPhone).join("\n") || null,
      supplier.emails.join("\n") || null,
      linkCell(supplier.site_url),
      linkCell(supplier.source_url),
      supplier.score.total,
      supplier.score.why,
      supplier.note,
    ]),
  ];
}
