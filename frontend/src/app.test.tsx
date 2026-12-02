import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "./app";

afterEach(() => {
  localStorage.clear();
  vi.unstubAllGlobals();
});

it.each(["/", "/shortlist", "/nope"])("без ключа на %s показывает только окно входа", (path) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(screen.getByLabelText("Ключ доступа")).toBeInTheDocument();
  expect(screen.queryByText("Найти поставщиков")).not.toBeInTheDocument();
  expect(screen.queryAllByText("Шорт-лист")).toHaveLength(0);
  expect(screen.queryByText("Как это работает")).not.toBeInTheDocument();
});

it("с ключом показывает неизвестный маршрут", () => {
  localStorage.setItem("access-key", "key");
  const client = new QueryClient();
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/nope"]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(screen.getByRole("heading", { name: "Страница не найдена" })).toBeInTheDocument();
});

it("после входа показывает навигацию, выделяет раздел и скрывает интерфейс при выходе", async () => {
  const fetchMock = vi.fn((request: Request) =>
    Promise.resolve(
      request.url.endsWith("/access")
        ? new Response(null, { status: 204 })
        : new Response("[]", { headers: { "Content-Type": "application/json" } }),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.change(screen.getByLabelText("Ключ доступа"), { target: { value: "key" } });
  fireEvent.click(screen.getByRole("button", { name: "Войти" }));
  const submit = await screen.findByRole("button", { name: "Найти поставщиков" });
  await waitFor(() => {
    expect(submit).toBeEnabled();
  });
  expect(screen.getByRole("link", { name: "Поиск" })).toHaveAttribute("aria-current", "page");
  fireEvent.click(screen.getByRole("link", { name: "Шорт-лист" }));
  expect(screen.getByRole("link", { name: "Шорт-лист" })).toHaveAttribute("aria-current", "page");
  fireEvent.click(screen.getByRole("link", { name: "Поиск" }));
  expect(screen.getByRole("link", { name: "Поиск" })).toHaveAttribute("aria-current", "page");
  expect(fetchMock.mock.calls.filter(([request]) => request.url.endsWith("/regions"))).toHaveLength(
    1,
  );
  fireEvent.click(screen.getByRole("button", { name: "Выйти" }));
  expect(screen.getByLabelText("Ключ доступа")).toBeInTheDocument();
  expect(screen.queryByRole("navigation")).not.toBeInTheDocument();
});
