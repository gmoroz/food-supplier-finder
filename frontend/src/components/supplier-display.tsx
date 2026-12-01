import type { Fact, Supplier } from "../services/search";

const supplierTypes: Record<Supplier["supplier_type"], string> = {
  manufacturer: "Производитель",
  distributor: "Дистрибьютор",
  wholesaler: "Оптовая компания",
  unknown: "Тип не указан",
};

const supplierRegions: Record<Supplier["region_match"], string> = {
  in_region: "В регионе",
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
export function FactValue({ fact }: { fact: Fact | null }) {
  return fact ? (
    <a className="underline" href={fact.source_url} target="_blank" rel="noreferrer">
      {fact.value}
    </a>
  ) : (
    "не нашли на сайте — уточните у поставщика"
  );
}
