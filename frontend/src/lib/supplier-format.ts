import type { Declarations, Supplier } from "../services/search";

export const supplierTypes: Record<Supplier["supplier_type"], string> = {
  manufacturer: "Производитель",
  distributor: "Дистрибьютор",
  wholesaler: "Оптовая компания",
  unknown: "Тип не указан",
};

export const legalStatuses: Record<NonNullable<Supplier["legal"]>["status"], string> = {
  check_failed: "не удалось проверить",
  active: "действует",
  inactive: "не действует",
};

/** Форматирует число с существительным в форме, соответствующей числу. */
export function formatRussianCount(count: number, one: string, few: string, many: string): string {
  const category = new Intl.PluralRules("ru-RU").select(count);
  const noun = category === "one" ? one : category === "few" ? few : many;
  return `${String(count)} ${noun}`;
}

const legalFormAbbreviations = [
  ["ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ", "ООО"],
  ["АКЦИОНЕРНОЕ ОБЩЕСТВО", "АО"],
  ["ПУБЛИЧНОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО", "ПАО"],
  ["ЗАКРЫТОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО", "ЗАО"],
  ["ИНДИВИДУАЛЬНЫЙ ПРЕДПРИНИМАТЕЛЬ", "ИП"],
] as const;

/** Сокращает организационно-правовую форму в начале названия. */
export function formatLegalName(legalName: string): string {
  const normalizedName = legalName.toUpperCase();
  const matchedForm = legalFormAbbreviations.find(
    ([form]) => normalizedName.startsWith(form) && /^(?:\s|$)/.test(legalName.slice(form.length)),
  );
  if (!matchedForm) return legalName;
  return `${matchedForm[1]}${legalName.slice(matchedForm[0].length)}`;
}

/** Форматирует срок действия декларации из даты реестра. */
export function formatDeclarationValidity(validUntil: string | null): string {
  return validUntil ? `до ${validUntil.split("-").reverse().join(".")}` : "бессрочно";
}

/** Сводка по найденным декларациям: сколько действующих среди проверенных. */
export function formatDeclarationsCount(declarations: Declarations): string {
  return declarations.active_count
    ? `Действующих: ${String(declarations.active_count)} из ${String(declarations.checked_count)} проверенных`
    : `Действующих нет, проверено ${String(declarations.checked_count)}`;
}

/** Форматирует российский номер телефона из одиннадцати цифр. */
export function formatPhone(phone: string): string {
  return phone.replace(/^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/, "+7 $1 $2-$3-$4");
}
