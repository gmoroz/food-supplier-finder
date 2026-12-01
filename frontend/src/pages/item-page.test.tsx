import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../app";
import { renderScreen } from "../test/render-screen";
import { ItemPage } from "./item-page";

afterEach(() => vi.unstubAllGlobals());

function itemResponse() {
  return new Response(
    JSON.stringify({
      id: 21,
      title: "Элемент 21",
      description: "Описание",
      created_at: "",
      updated_at: "",
    }),
    { headers: { "Content-Type": "application/json" } },
  );
}

async function showDeleteError(error: unknown): Promise<HTMLElement> {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) =>
      request.method === "DELETE"
        ? Promise.resolve().then(() => {
            throw error;
          })
        : Promise.resolve(itemResponse()),
    ),
  );
  renderScreen(<App />, "/items/21");
  expect(await screen.findByRole("heading", { name: "Элемент 21" })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Удалить" }));
  return screen.findByRole("alert");
}

it("удаляет элемент, инвалидирует список и возвращается к нему", async () => {
  const user = userEvent.setup();
  const fetchMock = vi.fn((request: Request) => {
    if (request.method === "DELETE") return Promise.resolve(new Response(null, { status: 204 }));
    if (request.url.endsWith("/api/v1/items/21")) return Promise.resolve(itemResponse());
    return Promise.resolve(
      new Response(JSON.stringify({ items: [], total: 0 }), {
        headers: { "Content-Type": "application/json" },
      }),
    );
  });
  vi.stubGlobal("fetch", fetchMock);

  renderScreen(<App />, "/items/21");
  expect(await screen.findByRole("heading", { name: "Элемент 21" })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Удалить" }));

  expect(await screen.findByRole("heading", { name: "Элементы" })).toBeInTheDocument();
  expect(fetchMock.mock.calls.some(([request]) => request.method === "DELETE")).toBe(true);
});

it("показывает ошибку удаления в alert", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) => {
      if (request.method === "DELETE") {
        return Promise.resolve(
          new Response(JSON.stringify({ error_code: "not_found", message: "Нет записи" }), {
            status: 404,
            headers: { "Content-Type": "application/json" },
          }),
        );
      }
      return Promise.resolve(itemResponse());
    }),
  );

  renderScreen(<App />, "/items/21");
  expect(await screen.findByRole("heading", { name: "Элемент 21" })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Удалить" }));

  expect(await screen.findByRole("alert")).toHaveTextContent("Элемент уже удалён или не найден");
});

it("при ответе 500 на удаление не винит подключение", async () => {
  const user = userEvent.setup();
  vi.stubGlobal(
    "fetch",
    vi.fn((request: Request) =>
      Promise.resolve(
        request.method === "DELETE"
          ? new Response(JSON.stringify({ error_code: "internal", message: "Сбой" }), {
              status: 500,
              headers: { "Content-Type": "application/json" },
            })
          : itemResponse(),
      ),
    ),
  );

  renderScreen(<App />, "/items/21");
  expect(await screen.findByRole("heading", { name: "Элемент 21" })).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Удалить" }));

  const alert = await screen.findByRole("alert");
  expect(alert).toHaveTextContent("Не удалось удалить элемент. Попробуйте ещё раз.");
  expect(alert).not.toHaveTextContent("Проверьте подключение");
});

it("показывает ошибку сети при удалении", async () => {
  const alert = await showDeleteError(new Error("Failed to fetch"));
  expect(alert).toHaveTextContent("Проверьте подключение");
});

it("показывает ошибку дедлайна при удалении", async () => {
  const alert = await showDeleteError(new DOMException("deadline", "TimeoutError"));
  expect(alert).toHaveTextContent("Сервер не ответил вовремя");
});

it("показывает запасное сообщение при неизвестной ошибке удаления", async () => {
  const alert = await showDeleteError("unexpected");
  expect(alert).toHaveTextContent("Попробуйте ещё раз");
});

it("загружает элемент по идентификатору маршрута", async () => {
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(itemResponse()));
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/items/21"]}>
        <Routes>
          <Route path="/items/:id" element={<ItemPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(await screen.findByRole("heading", { name: "Элемент 21" })).toBeInTheDocument();
});
