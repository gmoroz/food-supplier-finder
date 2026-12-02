import { expect, it } from "vitest";
import writeExcelFile from "write-excel-file/node";
import { readSheet } from "read-excel-file/node";
import { supplier } from "../test/supplier-fixture";
import { shortlistSheet } from "./shortlist-excel";

it("записывает полные и отсутствующие сведения в Excel", async () => {
  const fact = { value: "Значение", evidence_text: "Текст", source_url: "https://example.com" };
  const complete = {
    ...supplier,
    city: fact,
    address: fact,
    work_region: fact,
    min_order: fact,
    price: fact,
    delivery: fact,
    documents: fact,
    legal: {
      inn: "1234567890",
      status: "active" as const,
      legal_name: "ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ Пример",
      registered_on: null,
    },
    declarations: {
      status: "found" as const,
      active_count: 2,
      checked_count: 5,
      latest: [
        {
          number: "ЕАЭС N RU Д-RU.РА01.В.11111/24",
          product: "Говядина",
          valid_until: "2027-03-01",
          url: "https://pub.fsa.gov.ru/rds/declaration/view/1",
        },
        {
          number: "ЕАЭС N RU Д-RU.РА01.В.22222/24",
          product: "Свинина",
          valid_until: null,
          url: "https://pub.fsa.gov.ru/rds/declaration/view/2",
        },
      ],
    },
    note: "Заметка",
  };
  const empty = {
    ...supplier,
    name: "Другой",
    offering: null,
    phones: [],
    emails: [],
    legal: null,
  };
  const buffer = await writeExcelFile(shortlistSheet([complete, empty])).toBuffer();
  const rows = await readSheet(buffer);
  expect(rows[0]).toEqual([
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
  ]);
  // Формулу без вычисленного значения read-excel-file читает как пустую ячейку; ссылки проверяет тест ниже.
  expect(rows[1]).toEqual([
    "Поставщик",
    "ООО Пример · ИНН 1234567890",
    "действует",
    "Производитель",
    "Говядина",
    "Значение",
    "Значение",
    "Значение",
    "Значение",
    "Значение",
    "Значение",
    "Значение",
    "Действующих: 2 из 5 проверенных\nЕАЭС N RU Д-RU.РА01.В.11111/24, до 01.03.2027\nЕАЭС N RU Д-RU.РА01.В.22222/24, бессрочно",
    "+7 999 000-00-00",
    "info@supplier.example",
    null,
    null,
    55,
    "В вашем регионе",
    "Заметка",
  ]);
  expect(rows[2]).toEqual([
    "Другой",
    null,
    null,
    "Производитель",
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    null,
    55,
    "В вашем регионе",
    null,
  ]);
});

it("пишет, что деклараций нет или реестр не ответил", () => {
  const sheet = shortlistSheet(
    (["not_found", "check_failed"] as const).map((status) => ({
      ...supplier,
      declarations: { status, active_count: 0, checked_count: 0, latest: [] },
    })),
  );
  expect(sheet.slice(1).map((row) => row[12])).toEqual([
    "Деклараций на этот ИНН в реестре нет",
    "Реестр Росаккредитации не ответил",
  ]);
});

it("пишет сайт и страницу поставщика ссылками, а слишком длинный адрес — текстом", () => {
  const quoted = 'https://supplier.example/?q="мясо"';
  const long = `https://supplier.example/${"a".repeat(256)}`;
  const [, row] = shortlistSheet([{ ...supplier, site_url: quoted, source_url: long }]);
  expect(row?.slice(15, 17)).toEqual([
    { type: "Formula", value: 'HYPERLINK("https://supplier.example/?q=""мясо""")' },
    long,
  ]);
});
