import { screen } from "@testing-library/react";
import { renderScreen } from "../test/render-screen";
import { describe, expect, it } from "vitest";
import { supplier } from "../test/supplier-fixture";
import { SupplierCard } from "./supplier-card";

describe("карточка поставщика", () => {
  it("показывает доказательства, контакты, рейтинг и отсутствующие сведения", () => {
    renderScreen(<SupplierCard supplier={supplier} />);
    expect(screen.getByRole("link", { name: "Говядина" })).toHaveAttribute(
      "href",
      supplier.offering?.source_url,
    );
    expect(screen.getByRole("link", { name: "Говядина" })).toHaveAttribute("target", "_blank");
    expect(screen.getByRole("link", { name: "+79990000000" })).toHaveAttribute(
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
    expect(screen.getAllByText("не нашли на сайте — уточните у поставщика")).toHaveLength(7);
    expect(screen.getByText("Релевантность: 20")).toBeInTheDocument();
  });
  it("показывает действующее юрлицо и год регистрации", () => {
    renderScreen(
      <SupplierCard
        supplier={{
          ...supplier,
          legal: {
            inn: "123",
            status: "active",
            legal_name: "ООО Пример",
            registered_on: "2012-01-01",
          },
        }}
      />,
    );
    expect(screen.getByText(/действует.*ООО Пример.*2012 года/)).toBeInTheDocument();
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
