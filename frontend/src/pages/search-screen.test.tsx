import { fireEvent, screen, waitFor } from "@testing-library/react";
import { useLocation } from "react-router";
import type { Search } from "../services/search";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderScreen } from "../test/render-screen";
import { supplier } from "../test/supplier-fixture";
import { SearchScreen } from "./search-screen";

const completed: Search = {
  id: "search-1",
  category: "мясо",
  region: "Казань",
  status: "done",
  failure: null,
  created_at: "2026-01-01T10:00:00Z",
  finished_at: "2026-01-01T11:00:00Z",
  can_refresh: true,
  progress: {
    sites_total: 4,
    sites_processed: 4,
    suppliers_found: 0,
    not_suppliers: 2,
    failed_sites: 2,
  },
  suppliers: [],
  previous_search_id: null,
};
function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
function Location() {
  const location = useLocation();
  return <span data-testid="location">{location.search}</span>;
}

describe("поиск поставщиков", () => {
  afterEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });
  it("проверяет ключ и показывает ошибку при отказе", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error_code: "unauthorized", message: "Нет доступа" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    renderScreen(<SearchScreen />);
    await user.type(screen.getByLabelText("Ключ доступа"), "wrong");
    await user.click(screen.getByRole("button", { name: "Войти" }));
    expect(await screen.findByText("Ключ не подошёл")).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBeNull();
  });
  it("сохраняет подтверждённый ключ и позволяет выйти", async () => {
    const user = userEvent.setup();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    renderScreen(<SearchScreen />);
    await user.type(screen.getByLabelText("Ключ доступа"), "valid");
    await user.click(screen.getByRole("button", { name: "Войти" }));
    expect(await screen.findByRole("button", { name: "Выйти" })).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBe("valid");
    await user.click(screen.getByRole("button", { name: "Выйти" }));
    expect(screen.getByLabelText("Ключ доступа")).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBeNull();
  });
  it("отклоняет короткие и длинные поля", () => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(<SearchScreen />);
    const category = screen.getByLabelText("Категория");
    const region = screen.getByLabelText("Город или регион");
    fireEvent.change(category, { target: { value: "а" } });
    fireEvent.change(region, { target: { value: "б" } });
    fireEvent.click(screen.getByRole("button", { name: "Найти поставщиков" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Категория: от 2 до 120");
    fireEvent.change(category, { target: { value: "а".repeat(121) } });
    fireEvent.change(region, { target: { value: "б".repeat(81) } });
    fireEvent.click(screen.getByRole("button", { name: "Найти поставщиков" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Регион: от 2 до 80");
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it.each([
    ["говядина охлаждённая", "Екатеринбург"],
    ["замороженные полуфабрикаты", "Казань"],
    ["упаковка для доставки еды", "Москва"],
  ])("пример %s / %s заполняет и отправляет форму", async (category, region) => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(completed));
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(<SearchScreen />);
    fireEvent.click(screen.getByRole("button", { name: `${category} / ${region}` }));
    expect(screen.getByLabelText("Категория")).toHaveValue(category);
    expect(screen.getByLabelText("Город или регион")).toHaveValue(region);
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(1);
    });
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(await request.clone().json()).toEqual({ category, region, refresh: false });
  });
  it("пример запускает поиск, открывает адрес и обновляет результат", async () => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(jsonResponse(completed)));
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(
      <>
        <SearchScreen />
        <Location />
      </>,
    );
    fireEvent.click(screen.getByRole("button", { name: "говядина охлаждённая / Екатеринбург" }));
    expect(await screen.findByText(/Найдено 0 поставщиков из 4 сайтов/)).toBeInTheDocument();
    expect(screen.getByText(/Измените формулировку или регион/)).toBeInTheDocument();
    expect(screen.getByText(/Дата результата/)).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("?search=search-1");
    fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
    const request = fetchMock.mock.calls[1]?.[0] as Request;
    expect(await request.clone().json()).toEqual({
      category: "мясо",
      region: "Казань",
      refresh: true,
    });
  });
  it("открывает сохранённый результат и показывает отказ сервера при запуске", async () => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(completed))
      .mockResolvedValueOnce(
        jsonResponse(
          { error_code: "daily_limit_exceeded", message: "Дневной лимит исчерпан" },
          429,
        ),
      );
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(<SearchScreen />, "/?search=search-1");
    expect(await screen.findByText(/Найдено 0 поставщиков/)).toBeInTheDocument();
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/v1/searches/search-1");
    fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Дневной лимит исчерпан");
  });
  it("сбрасывает ключ после 401 при загрузке поиска", async () => {
    localStorage.setItem("access-key", "key");
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          jsonResponse({ error_code: "unauthorized", message: "Нет доступа" }, 401),
        ),
    );
    renderScreen(<SearchScreen />, "/?search=search-1");
    expect(await screen.findByLabelText("Ключ доступа")).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBeNull();
  });
  it("показывает отсчёт и прошлый результат после временного сбоя", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      id: "failed",
      status: "failed",
      can_refresh: false,
      failure: { reason: "stalled", retryable: true, retry_after_seconds: 30 },
      previous_search_id: "search-1",
    };
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockImplementation((request: Request) =>
          Promise.resolve(jsonResponse(request.url.endsWith("/failed") ? failed : completed)),
        ),
    );
    renderScreen(<SearchScreen />, "/?search=failed");
    expect(await screen.findByText("Прошлый результат")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Повторить через/ })).toBeDisabled();
    expect(screen.getAllByText(/Дата результата/)).toHaveLength(2);
  });
  it("обновляет и прекращает опрос после завершения", async () => {
    localStorage.setItem("access-key", "key");
    const running: Search = {
      ...completed,
      status: "running",
      finished_at: null,
      can_refresh: false,
      progress: { ...completed.progress, sites_processed: 1, suppliers_found: 1 },
      suppliers: [supplier],
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(running))
      .mockResolvedValue(jsonResponse(completed));
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(<SearchScreen />, "/?search=search-1");
    expect(await screen.findByText("Обработано 1 из 4 сайтов")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Поставщик" })).toBeInTheDocument();
    expect(
      await screen.findByText(/Измените формулировку или регион/, {}, { timeout: 10000 }),
    ).toBeInTheDocument();
    await new Promise((resolve) => setTimeout(resolve, 2200));
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });
  it("повторяет поиск по окончании паузы", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      status: "failed",
      can_refresh: false,
      failure: { reason: "stalled", retryable: true, retry_after_seconds: 3 },
    };
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse(failed))
      .mockResolvedValueOnce(jsonResponse(completed));
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(<SearchScreen />, "/?search=search-1");
    expect(await screen.findByRole("button", { name: /Повторить через/ })).toBeDisabled();
    const retry = await screen.findByRole("button", { name: "Повторить" }, { timeout: 10000 });
    fireEvent.click(retry);
    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalledTimes(2);
    });
    const request = fetchMock.mock.calls[1]?.[0] as Request;
    expect(await request.clone().json()).toEqual({
      category: "мясо",
      region: "Казань",
      refresh: false,
    });
    expect(await screen.findByRole("button", { name: "Обновить" })).toBeInTheDocument();
  });
  it("не предлагает повтор при постоянном сбое", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      status: "failed",
      can_refresh: false,
      failure: { reason: "source_rejected", retryable: false, retry_after_seconds: 0 },
    };
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(jsonResponse(failed)));
    renderScreen(<SearchScreen />, "/?search=search-1");
    expect(await screen.findByText("Сервис временно недоступен.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Повторить/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Обновить" })).not.toBeInTheDocument();
  });
});
