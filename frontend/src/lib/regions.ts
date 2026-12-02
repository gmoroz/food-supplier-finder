import type { Region } from "../services/search";

export const REGION_SELECTION_ERROR = "Выберите город или регион из списка";
const REGION_LIMIT = 20;

/** Ограничивает выдачу, ставя совпадения с начала названия первыми. */
export function matchingRegions(names: { region: Region; name: string }[], query: string) {
  const prefix: Region[] = [];
  const contains: Region[] = [];
  for (const { region, name } of names) {
    if (name.startsWith(query)) prefix.push(region);
    else if (contains.length < REGION_LIMIT && name.includes(query)) contains.push(region);
    if (prefix.length === REGION_LIMIT) break;
  }
  return [...prefix, ...contains].slice(0, REGION_LIMIT);
}

/** Нормализует название для поиска по справочнику. */
export function normalizeRegion(value: string) {
  return value.trim().replace(/\s+/g, " ").toLocaleLowerCase("ru").replaceAll("ё", "е");
}

/** Возвращает запись справочника при точном нормализованном совпадении. */
export function findRegion(regions: Region[], value: string) {
  const query = normalizeRegion(value);
  return regions.find((region) => normalizeRegion(region.name) === query);
}
