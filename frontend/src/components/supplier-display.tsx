import type { Fact, Supplier } from "../services/search";

const supplierTypes: Record<Supplier["supplier_type"], string> = {
  manufacturer: "Производитель",
  distributor: "Дистрибьютор",
  wholesaler: "Оптовая компания",
  unknown: "Тип не указан",
};

const supplierRegions: Record<Supplier["region_match"], string> = {
  in_region: "В вашем регионе",
  delivers: "Доставляет в регион",
  other_region: "Другой регион",
  unknown: "Регион не указан",
};

const scoreLabels = [
  ["relevance", "Релевантность"],
  ["region", "Регион"],
  ["contacts", "Контакты"],
  ["terms", "Условия"],
  ["legal", "Юрлицо"],
  ["documents", "Документы"],
] as const satisfies readonly (readonly [keyof Supplier["score"], string])[];

/** Показывает тип поставщика на русском языке. */
export function SupplierTypeLabel({ supplierType }: { supplierType: Supplier["supplier_type"] }) {
  return supplierTypes[supplierType];
}

/** Показывает совпадение региона на русском языке. */
export function SupplierRegionLabel({ regionMatch }: { regionMatch: Supplier["region_match"] }) {
  return supplierRegions[regionMatch];
}

/** Показывает значения компонентов рейтинга в карточке. */
export function ScoreBreakdown({ score }: { score: Supplier["score"] }) {
  return scoreLabels.map(([key, label]) => (
    <div key={key}>
      {label}: {score[key]}
    </div>
  ));
}

/** Показывает веса компонентов рейтинга в таблице окна рейтинга. */
export function ScoreWeights({ weights }: { weights: Record<string, number> }) {
  return scoreLabels.map(([key, label]) => (
    <tr key={key}>
      <td>{label}</td>
      <td>{weights[key]}</td>
    </tr>
  ));
}

/** Показывает значение факта со ссылкой на источник или пояснением об отсутствии. */
export function FactValue({
  fact,
  label,
  supplierName,
}: {
  fact: Fact | null;
  label: string;
  supplierName: string;
}) {
  return fact ? (
    <>
      <span>{fact.value}</span>{" "}
      <a
        className="inline-flex min-h-6 items-center gap-0.5 text-sm font-medium text-primary underline underline-offset-2"
        href={fact.source_url}
        target="_blank"
        rel="noreferrer"
        aria-label={`Источник: ${label} — ${supplierName}`}
      >
        Источник
        {/* Значок рисуется SVG: символ ↗ шрифт с эмодзи выводит светлым квадратом на тёмной карточке. */}
        <svg
          aria-hidden="true"
          viewBox="0 0 12 12"
          className="size-3"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
        >
          <path d="M4 2h6v6M10 2 2 10" />
        </svg>
      </a>
    </>
  ) : (
    <span className="text-muted-foreground">не нашли на сайте — уточните у поставщика</span>
  );
}
