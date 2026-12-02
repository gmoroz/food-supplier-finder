import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { renderScreen } from "../test/render-screen";
import { supplier } from "../test/supplier-fixture";
import { SupplierCard } from "./supplier-card";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it("отправляет параметры поиска и копирует отредактированное письмо", async () => {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify({ subject: "Тема", body: "Текст" }), {
      headers: { "Content-Type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  const writeText = vi.fn().mockResolvedValue(undefined);
  Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
  renderScreen(<SupplierCard supplier={supplier} category="Мясо" region="Москва" />);
  fireEvent.click(screen.getByRole("button", { name: "Запросить КП" }));
  fireEvent.change(screen.getByLabelText("Объём закупки"), {
    target: { value: "300 кг в неделю" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Составить письмо" }));
  expect(await screen.findByLabelText("Тема")).toHaveValue("Тема");
  expect(screen.getByLabelText("Текст")).toHaveValue("Текст");
  const request = fetchMock.mock.calls[0]?.[0] as Request;
  expect(await request.clone().json()).toEqual({
    category: "Мясо",
    region: "Москва",
    volume: "300 кг в неделю",
  });
  fireEvent.change(screen.getByLabelText("Тема"), { target: { value: "Новая тема" } });
  fireEvent.click(screen.getByRole("button", { name: "Скопировать" }));
  await waitFor(() => {
    expect(writeText).toHaveBeenCalledWith("Новая тема\n\nТекст");
  });
  expect(await screen.findByText("Скопировано")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Открыть в почте" })).toHaveAttribute(
    "href",
    `mailto:info@supplier.example?subject=${encodeURIComponent("Новая тема")}&body=${encodeURIComponent("Текст")}`,
  );
});

it("повторяет запрос без контекста и показывает ошибку сервера и отсутствие почты", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(
        JSON.stringify({ error_code: "llm_unavailable", message: "Сервис письма недоступен" }),
        { status: 503, headers: { "Content-Type": "application/json" } },
      ),
    )
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ subject: "Тема", body: "Текст" }), {
        headers: { "Content-Type": "application/json" },
      }),
    );
  vi.stubGlobal("fetch", fetchMock);
  renderScreen(<SupplierCard supplier={{ ...supplier, emails: [] }} />);
  fireEvent.click(screen.getByRole("button", { name: "Запросить КП" }));
  fireEvent.click(screen.getByRole("button", { name: "Составить письмо" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Сервис письма недоступен");
  expect(await (fetchMock.mock.calls[0]?.[0] as Request).clone().json()).toEqual({});
  fireEvent.click(screen.getByRole("button", { name: "Составить письмо" }));
  expect(await screen.findByLabelText("Тема")).toHaveValue("Тема");
  expect(screen.queryByRole("link", { name: "Открыть в почте" })).not.toBeInTheDocument();
});
