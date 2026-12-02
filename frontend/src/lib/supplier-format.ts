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

/** Форматирует российский номер телефона из одиннадцати цифр. */
export function formatPhone(phone: string): string {
  return phone.replace(/^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/, "+7 $1 $2-$3-$4");
}
