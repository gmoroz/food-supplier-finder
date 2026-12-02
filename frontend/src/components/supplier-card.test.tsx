import { fireEvent, screen, within } from "@testing-library/react";
import { renderScreen } from "../test/render-screen";
import { describe, expect, it } from "vitest";
import { supplier } from "../test/supplier-fixture";
import { SupplierCard } from "./supplier-card";
import { formatLegalName, formatPhone } from "../lib/supplier-format";

describe("карточка поставщика", () => {
  it("показывает действующие декларации со ссылками и сроками", () => {
    const latest = [
      {
        number: "Декларация 1",
        product: "Молоко",
        valid_until: "2027-01-02",
        url: "https://pub.fsa.gov.ru/1",
      },
      {
        number: "Декларация 2",
        product: "Сыр",
        valid_until: null,
        url: "https://pub.fsa.gov.ru/2",
      },
      {
        number: "Декларация 3",
        product: "Длинное описание продукта",
        valid_until: "2028-12-31",
        url: "https://pub.fsa.gov.ru/3",
      },
    ];
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          declarations: { status: "found", active_count: 3, checked_count: 5, latest },
        }}
      />,
    );
    expect(screen.getByText("Действующих: 3 из 5 проверенных")).toBeInTheDocument();
    for (const declaration of latest) {
      const link = screen.getByRole("link", { name: declaration.number });
      expect(link).toHaveAttribute("href", declaration.url);
      expect(link).toHaveAttribute("target", "_blank");
      expect(link).toHaveAttribute("rel", "noopener noreferrer");
      expect(screen.getByTitle(declaration.product)).toHaveTextContent(declaration.product);
    }
    expect(screen.getByText("до 02.01.2027")).toBeInTheDocument();
    expect(screen.getByText("до 31.12.2028")).toBeInTheDocument();
    expect(screen.getByText("бессрочно")).toBeInTheDocument();
  });
  it("показывает отсутствие действующих деклараций", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          declarations: { status: "found", active_count: 0, checked_count: 4, latest: [] },
        }}
      />,
    );
    expect(screen.getByText("Действующих нет, проверено 4")).toBeInTheDocument();
  });
  it("показывает отсутствие деклараций в реестре", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          declarations: { status: "not_found", active_count: 0, checked_count: 0, latest: [] },
        }}
      />,
    );
    expect(
      screen.getByText("В реестре Росаккредитации деклараций на этот ИНН не нашли"),
    ).toBeInTheDocument();
  });
  it("предлагает ручную проверку при ошибке реестра", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          declarations: { status: "check_failed", active_count: 0, checked_count: 0, latest: [] },
        }}
      />,
    );
    expect(screen.getByText(/Реестр Росаккредитации не ответил/)).toBeInTheDocument();
    const link = screen.getByRole("link", { name: "проверьте вручную" });
    expect(link).toHaveAttribute("href", "https://pub.fsa.gov.ru/rds/declaration");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });
  it("не показывает блок при отсутствии проверки деклараций", () => {
    renderScreen(<SupplierCard supplier={{ ...supplier, declarations: null }} />);
    expect(screen.queryByRole("heading", { name: "Декларации ЕАЭС" })).not.toBeInTheDocument();
  });
  it("показывает восемь значений отдельно от их источников", () => {
    const fields = [
      ["price", "Цена"],
      ["min_order", "Минимальный заказ"],
      ["delivery", "Доставка"],
      ["offering", "Поставляет"],
      ["city", "Город"],
      ["work_region", "Регион работы"],
      ["address", "Адрес"],
      ["documents", "Документы"],
    ] as const;
    const facts = fields.map(([field, label]) => ({
      field,
      label,
      value: `Значение: ${label}`,
      evidence_text: label,
      source_url: `https://supplier.example/${field}#:~:text=${encodeURIComponent(label)}`,
    }));
    renderScreen(
      <SupplierCard
        supplier={{ ...supplier, ...Object.fromEntries(facts.map((fact) => [fact.field, fact])) }}
      />,
    );
    for (const { value, label, source_url: url } of facts) {
      expect(screen.getByText(value)).toBeInTheDocument();
      expect(screen.queryByRole("link", { name: value })).not.toBeInTheDocument();
      const link = screen.getByRole("link", { name: `Источник: ${label} — Поставщик` });
      expect(link).not.toContainElement(screen.getByText(value));
      expect(link).toHaveTextContent(/^Источник$/);
      expect(link).toHaveAttribute("href", url);
      expect(link).toHaveAttribute("target", "_blank");
    }
  });
  it("показывает доказательства, контакты, рейтинг и отсутствующие сведения", () => {
    renderScreen(<SupplierCard supplier={supplier} />);
    expect(screen.getByRole("link", { name: "Источник: Поставляет — Поставщик" })).toHaveAttribute(
      "href",
      supplier.offering?.source_url,
    );
    expect(screen.getByRole("link", { name: "Источник: Поставляет — Поставщик" })).toHaveAttribute(
      "target",
      "_blank",
    );
    expect(screen.getByRole("link", { name: "+7 999 000-00-00" })).toHaveAttribute(
      "href",
      "tel:+79990000000",
    );
    expect(screen.getByRole("link", { name: "info@supplier.example" })).toHaveAttribute(
      "href",
      "mailto:info@supplier.example",
    );
    expect(screen.getByText("Рейтинг: 55 / 100")).toBeInTheDocument();
    expect(screen.getByText("В вашем регионе")).toBeInTheDocument();
    expect(screen.getByText("ИНН на сайте не указан")).toBeInTheDocument();
    const missing = screen.getAllByText("не нашли на сайте — уточните у поставщика");
    expect(missing).toHaveLength(7);
    const definitions = screen
      .getAllByRole("definition")
      .filter((definition) =>
        within(definition).queryByText("не нашли на сайте — уточните у поставщика"),
      );
    expect(definitions).toHaveLength(7);
    for (const definition of definitions)
      expect(within(definition).queryByRole("link")).not.toBeInTheDocument();
    fireEvent.click(screen.getByText("Разбивка рейтинга"));
    expect(screen.getByText("Релевантность: 20")).toBeInTheDocument();
  });
  it("раскрывает контакты и располагает юрлицо перед заметкой", () => {
    const phones = Array.from(
      { length: 14 },
      (_, index) => `+799900000${String(index).padStart(2, "0")}`,
    );
    const emails = Array.from({ length: 10 }, (_, index) => `supplier${String(index)}@example.com`);
    renderScreen(<SupplierCard supplier={{ ...supplier, phones, emails }} />);
    const contacts = screen.getByRole("region", { name: "Контакты" });
    expect(
      within(contacts)
        .getAllByRole("link")
        .filter((link) => link.getAttribute("href")?.startsWith("tel:")),
    ).toHaveLength(1);
    expect(
      within(contacts)
        .getAllByRole("link")
        .filter((link) => link.getAttribute("href")?.startsWith("mailto:")),
    ).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Все контакты: 14 телефонов, 10 почт" }));
    expect(
      within(contacts)
        .getAllByRole("link")
        .filter((link) => link.getAttribute("href")?.startsWith("tel:")),
    ).toHaveLength(14);
    expect(
      within(contacts)
        .getAllByRole("link")
        .filter((link) => link.getAttribute("href")?.startsWith("mailto:")),
    ).toHaveLength(10);
    expect(screen.getByRole("button", { name: "Скрыть контакты" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    const legal = screen.getByRole("region", { name: "Юрлицо" });
    expect(contacts.compareDocumentPosition(legal) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(
      legal.compareDocumentPosition(screen.getByRole("button", { name: "Добавить заметку" })) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });
  it("показывает действующее юрлицо и год регистрации", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          legal: {
            inn: "123",
            status: "active",
            legal_name: "ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ Пример",
            registered_on: "2012-01-01",
          },
        }}
      />,
    );
    expect(screen.getByText(/действует/)).toBeInTheDocument();
    expect(screen.getByTitle("ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ Пример")).toHaveTextContent(
      "ООО Пример",
    );
    expect(screen.getByText(/2012 года/)).toBeInTheDocument();
  });
  it("показывает неактивное юрлицо", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          legal: { inn: "123", status: "inactive", legal_name: null, registered_on: null },
        }}
      />,
    );
    expect(screen.getByText(/не действует/)).toBeInTheDocument();
  });
  it("показывает пустую заметку свернутой и открывает сфокусированный редактор", () => {
    renderScreen(<SupplierCard supplier={supplier} />);
    fireEvent.click(screen.getByRole("button", { name: "Добавить заметку" }));
    expect(screen.getByLabelText("Заметка")).toHaveFocus();
    expect(screen.getByText("0 / 2000")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Сохранить" })).toBeInTheDocument();
  });
  it("сохраняет черновик заметки при сворачивании редактора", () => {
    renderScreen(<SupplierCard supplier={supplier} />);
    fireEvent.click(screen.getByRole("button", { name: "Добавить заметку" }));
    fireEvent.change(screen.getByLabelText("Заметка"), { target: { value: "Позвонить завтра" } });
    fireEvent.click(screen.getByRole("button", { name: "Свернуть редактор заметки" }));
    expect(screen.getByRole("button", { name: "Добавить заметку" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Добавить заметку" }));
    expect(screen.getByLabelText("Заметка")).toHaveValue("Позвонить завтра");
  });
  it("показывает сохраненную заметку текстом и предлагает ее изменить", () => {
    renderScreen(<SupplierCard supplier={{ ...supplier, note: "Уточнить условия" }} />);
    expect(screen.getByText("Уточнить условия")).toBeInTheDocument();
    expect(screen.queryByLabelText("Заметка")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
    expect(screen.getByLabelText("Заметка")).toHaveValue("Уточнить условия");
  });
  it("сокращает организационно-правовую форму только в начале названия", () => {
    const names = [
      ["ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ Пример", "ООО Пример"],
      ["Акционерное общество Пример", "АО Пример"],
      ["Публичное акционерное общество Пример", "ПАО Пример"],
      ["ЗАКРЫТОЕ АКЦИОНЕРНОЕ ОБЩЕСТВО Пример", "ЗАО Пример"],
      ["Индивидуальный предприниматель Иванов Иван", "ИП Иванов Иван"],
      [
        "Пример общество с ограниченной ответственностью",
        "Пример общество с ограниченной ответственностью",
      ],
    ] as const;
    for (const [fullName, expected] of names) expect(formatLegalName(fullName)).toBe(expected);
  });
  it("форматирует только российские номера из одиннадцати цифр", () => {
    expect(formatPhone("+74957928008")).toBe("+7 495 792-80-08");
    expect(formatPhone("+7999000000")).toBe("+7999000000");
    expect(formatPhone("84957928008")).toBe("84957928008");
  });
  it("подписывает раскрытые группы контактов и сохраняет исходные адреса ссылок", () => {
    const phone = "+74957928008";
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          phones: [phone, "+79990000000"],
          emails: ["info@supplier.example", "sales@supplier.example"],
        }}
      />,
    );
    const contacts = screen.getByRole("region", { name: "Контакты" });
    fireEvent.click(screen.getByRole("button", { name: "Все контакты: 2 телефона, 2 почты" }));
    expect(within(contacts).getByText("Телефоны")).toBeInTheDocument();
    expect(within(contacts).getByText("Почта")).toBeInTheDocument();
    expect(within(contacts).getByRole("link", { name: "+7 495 792-80-08" })).toHaveAttribute(
      "href",
      `tel:${phone}`,
    );
    expect(within(contacts).getByRole("link", { name: "Сайт" })).toHaveAttribute(
      "href",
      supplier.site_url,
    );
    expect(within(contacts).getByRole("link", { name: "Где нашли" })).toHaveAttribute(
      "href",
      supplier.source_url,
    );
    expect(within(contacts).getByRole("group", { name: "Телефоны и почта" })).toHaveClass(
      "md:grid-cols-2",
    );
  });
  it("показывает неудачную проверку юрлица", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          legal: { inn: "123", status: "check_failed", legal_name: null, registered_on: null },
        }}
      />,
    );
    expect(screen.getByText(/не удалось проверить/)).toBeInTheDocument();
  });
});
