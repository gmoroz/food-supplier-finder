import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { useLocation } from "react-router";
import type { Region, Search } from "../services/search";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderScreen } from "../test/render-screen";
import { supplier } from "../test/supplier-fixture";
import { App } from "../app";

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
  unavailable_sources: [],
  previous_search_id: null,
};
function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}
const directory: Region[] = [
  { name: "Новоекатериновка", region: "Приморский край" },
  { name: "Екатеринбург", region: "Свердловская область" },
  { name: "Казань", region: "Республика Татарстан" },
  { name: "Москва", region: null },
  { name: "Орёл", region: "Орловская область" },
  { name: "Республика Татарстан", region: null },
];

function mockFetch(
  searchFetch: (request: Request) => Promise<Response>,
  regionsFetch = () => Promise.resolve(jsonResponse(directory)),
  historyFetch = () => Promise.resolve(jsonResponse([])),
) {
  vi.stubGlobal("fetch", (request: Request) => {
    const path = new URL(request.url).pathname;
    if (path === "/api/v1/regions") return regionsFetch();
    if (path === "/api/v1/searches" && request.method === "GET") return historyFetch();
    return searchFetch(request);
  });
}

async function renderRegionPicker() {
  localStorage.setItem("access-key", "key");
  const fetchMock = vi.fn();
  mockFetch(fetchMock);
  const user = userEvent.setup();
  renderScreen(<App />);
  const region = screen.getByRole("combobox", { name: "Город или регион" });
  await waitFor(() => {
    expect(region).toBeEnabled();
  });
  return { user, region, fetchMock };
}

function Location() {
  const location = useLocation();
  return <span data-testid="location">{location.search}</span>;
}

describe("история поисков", () => {
  afterEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
  });

  it.each([200, 500])("скрывает пустую историю или ошибку загрузки (%s)", async (status) => {
    localStorage.setItem("access-key", "key");
    const history = vi.fn().mockResolvedValue(jsonResponse([], status));
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(completed)), undefined, history);
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByText(/Найдено 0 поставщиков из 4 сайтов,/)).toBeInTheDocument();
    await waitFor(() => {
      expect(history).toHaveBeenCalled();
    });
    expect(screen.queryByRole("region", { name: "Недавние поиски" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Найти поставщиков" })).toBeInTheDocument();
  });

  it("показывает порядок и статусы, открывает запись без POST", async () => {
    localStorage.setItem("access-key", "key");
    const history = [
      {
        id: "search-1",
        category: "мясо",
        region: "Казань",
        status: "done",
        suppliers_found: 5,
        requested_at: "2026-01-01T10:00:00Z",
      },
      {
        id: "search-2",
        category: "рыба",
        region: "Москва",
        status: "running",
        suppliers_found: 2,
        requested_at: "2026-01-02T10:00:00Z",
      },
      {
        id: "search-3",
        category: "овощи",
        region: "Орёл",
        status: "failed",
        failure_reason: null,
        suppliers_found: 0,
        requested_at: "2026-01-03T10:00:00Z",
      },
      {
        id: "search-4",
        category: "фрукты",
        region: "Москва",
        status: "failed",
        failure_reason: "no_candidates",
        suppliers_found: 0,
        requested_at: "2026-01-04T10:00:00Z",
      },
    ];
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(completed));
    mockFetch(fetchMock, undefined, () => Promise.resolve(jsonResponse(history)));
    renderScreen(
      <>
        <App />
        <Location />
      </>,
    );
    const section = await screen.findByRole("region", { name: "Недавние поиски" });
    const buttons = within(section).getAllByRole("button");
    expect(buttons).toHaveLength(4);
    expect(buttons[0]).toHaveTextContent("мясо");
    expect(buttons[0]).toHaveTextContent("5 поставщиков");
    expect(buttons[1]).toHaveTextContent("рыба");
    expect(buttons[1]).toHaveTextContent("идёт поиск");
    expect(buttons[2]).toHaveTextContent("овощи");
    expect(buttons[2]).toHaveTextContent("не удался");
    expect(buttons[3]).toHaveTextContent("ничего не нашли");
    fireEvent.click(within(section).getByRole("button", { name: /мясо/ }));
    expect(await screen.findByText(/Найдено 0 поставщиков из 4 сайтов,/)).toBeInTheDocument();
    expect(screen.getByTestId("location")).toHaveTextContent("?search=search-1");
    expect(fetchMock.mock.calls.map(([request]) => (request as Request).method)).toEqual(["GET"]);
  });

  it("перезапрашивает историю после запуска поиска", async () => {
    localStorage.setItem("access-key", "key");
    const history = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse([]))
      .mockResolvedValue(
        jsonResponse([
          {
            id: "search-1",
            category: "мясо",
            region: "Казань",
            status: "done",
            suppliers_found: 0,
            requested_at: "2026-01-01T10:00:00Z",
          },
        ]),
      );
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(completed)), undefined, history);
    renderScreen(<App />);
    const example = screen.getByRole("button", { name: "говядина охлаждённая / Екатеринбург" });
    await waitFor(() => {
      expect(example).toBeEnabled();
      expect(history).toHaveBeenCalledTimes(1);
    });
    fireEvent.click(example);
    expect(await screen.findByRole("region", { name: "Недавние поиски" })).toHaveTextContent(
      "мясо",
    );
    expect(history).toHaveBeenCalledTimes(2);
  });

  it("обновляет статус в истории, когда открытый поиск завершился", async () => {
    localStorage.setItem("access-key", "key");
    const entry = {
      id: "search-1",
      category: "мясо",
      region: "Казань",
      status: "running",
      suppliers_found: 0,
      requested_at: "2026-01-01T10:00:00Z",
    };
    const history = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse([entry]))
      .mockResolvedValue(jsonResponse([{ ...entry, status: "done", suppliers_found: 3 }]));
    const searchFetch = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ ...completed, status: "running", finished_at: null }))
      .mockResolvedValue(jsonResponse(completed));
    mockFetch(searchFetch, undefined, history);
    renderScreen(<App />, "/?search=search-1");
    const section = await screen.findByRole("region", { name: "Недавние поиски" });
    expect(section).toHaveTextContent("идёт поиск");
    await waitFor(
      () => {
        expect(section).toHaveTextContent("3 поставщика");
      },
      { timeout: 10000 },
    );
  });
});

describe("поиск поставщиков", () => {
  it("не отправляет произвольный регион", async () => {
    const { user, region, fetchMock } = await renderRegionPicker();
    fireEvent.change(screen.getByLabelText("Категория"), { target: { value: "мясо" } });
    await user.type(region, "мдаоуаолдца");
    expect(screen.getByRole("listbox")).toHaveTextContent(
      "Ничего не нашли — выберите город или регион из списка",
    );
    await user.click(screen.getByRole("button", { name: "Найти поставщиков" }));
    expect(await screen.findByText("Выберите город или регион из списка")).toBeInTheDocument();
    expect(region).toHaveAccessibleDescription("Выберите город или регион из списка");
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it.each([
    ["екат", "Екатеринбург Свердловская область"],
    ["орел", "Орёл Орловская область"],
    ["татарстан", "Республика Татарстан"],
  ])("ставит подходящий регион первым для ввода %s", async (query, expected) => {
    localStorage.setItem("access-key", "key");
    mockFetch(vi.fn());
    const user = userEvent.setup();
    renderScreen(<App />);
    const region = screen.getByRole("combobox");
    await waitFor(() => {
      expect(region).toBeEnabled();
    });
    await user.type(region, query);
    expect(screen.getAllByRole("option")[0]).toHaveAccessibleName(expected);
  });

  it("выбирает регион нажатием и не запускает поиск до отправки формы", async () => {
    const { user, region, fetchMock } = await renderRegionPicker();
    await user.type(region, "казан");
    await user.click(screen.getByRole("option", { name: "Казань Республика Татарстан" }));
    expect(region).toHaveValue("Казань");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("выбирает регион стрелками и Enter, а Esc закрывает список", async () => {
    const { user, region, fetchMock } = await renderRegionPicker();
    await user.type(region, "екат");
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowUp}");
    expect(screen.getByRole("option", { selected: true })).toHaveTextContent("Екатеринбург");
    await user.keyboard("{Enter}");
    expect(region).toHaveValue("Екатеринбург");
    expect(region).toHaveAttribute("aria-expanded", "false");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it.each([
    ["екатеринбург ", "Екатеринбург"],
    ["орел", "Орёл"],
  ])("канонизирует %s и показывает серверный 422 под полем", async (query, canonical) => {
    localStorage.setItem("access-key", "key");
    const rejected = "Выберите город или регион из списка";
    const fetchMock = vi.fn((_request: Request) =>
      Promise.resolve(jsonResponse({ error_code: "validation_error", message: rejected }, 422)),
    );
    mockFetch(fetchMock);
    renderScreen(<App />);
    const region = screen.getByRole("combobox");
    await waitFor(() => {
      expect(region).toBeEnabled();
    });
    fireEvent.change(screen.getByLabelText("Категория"), { target: { value: "мясо" } });
    fireEvent.change(region, { target: { value: query } });
    fireEvent.click(screen.getByRole("button", { name: "Найти поставщиков" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(rejected);
    expect(region).toHaveAccessibleDescription(rejected);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(request.method).toBe("POST");
    expect(await request.clone().json()).toEqual({
      category: "мясо",
      region: canonical,
      refresh: false,
    });
    fireEvent.change(region, { target: { value: "каз" } });
    await waitFor(() => {
      expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    });
  });

  it("объясняет недоступность справочника и загружает его при повторе", async () => {
    localStorage.setItem("access-key", "key");
    const regionsFetch = vi
      .fn<() => Promise<Response>>()
      .mockResolvedValueOnce(jsonResponse({}, 500))
      .mockResolvedValueOnce(jsonResponse(directory));
    mockFetch(vi.fn(), regionsFetch);
    renderScreen(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Не удалось загрузить список регионов",
    );
    expect(screen.getByRole("combobox")).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Повторить" }));
    await waitFor(() => {
      expect(screen.getByRole("combobox")).toBeEnabled();
    });
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(regionsFetch).toHaveBeenCalledTimes(2);
  });

  it("не показывает плашку, если все источники ответили", async () => {
    localStorage.setItem("access-key", "key");
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(completed)));
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByText(/Найдено 0 поставщиков/)).toBeInTheDocument();
    expect(screen.queryByText(/Результат неполный/)).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Повторить поиск" })).not.toBeInTheDocument();
  });

  it.each([
    [["yandex"], "не ответил источник Яндекс Поиск"],
    [["yandex", "productcenter"], "не ответили источники Яндекс Поиск, ProductCenter"],
  ] as const)("указывает не ответившие источники %j", async (sources, caption) => {
    localStorage.setItem("access-key", "key");
    mockFetch(
      vi.fn().mockResolvedValue(jsonResponse({ ...completed, unavailable_sources: sources })),
    );
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByRole("alert")).toHaveTextContent(`Результат неполный: ${caption}`);
    expect(screen.getByRole("button", { name: "Повторить поиск" })).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Обновить" })).not.toBeInTheDocument();
  });

  it("повторяет неполный поиск с теми же полями после Retry-After", async () => {
    localStorage.setItem("access-key", "key");
    const limited = new Response(
      JSON.stringify({
        error_code: "retry_too_early",
        message: "Повтор пока недоступен. Попробуйте позже.",
      }),
      { status: 429, headers: { "Content-Type": "application/json", "Retry-After": "2" } },
    );
    const post = vi
      .fn<(_request: Request) => Promise<Response>>()
      .mockResolvedValueOnce(limited)
      .mockImplementation(() => Promise.resolve(jsonResponse(completed)));
    mockFetch((request) =>
      request.method === "POST"
        ? post(request)
        : Promise.resolve(jsonResponse({ ...completed, unavailable_sources: ["productcenter"] })),
    );
    renderScreen(<App />, "/?search=search-1");
    fireEvent.click(await screen.findByRole("button", { name: "Повторить поиск" }));
    expect(await screen.findByRole("button", { name: "Повторить через 2 с" })).toBeDisabled();
    fireEvent.click(
      await screen.findByRole("button", { name: "Повторить поиск" }, { timeout: 10000 }),
    );
    expect(await screen.findByRole("button", { name: "Обновить" })).toBeInTheDocument();
    expect(post).toHaveBeenCalledTimes(2);
    const expected = { category: completed.category, region: completed.region, refresh: false };
    const requests = await Promise.all(post.mock.calls.map(([request]) => request.clone().json()));
    expect(requests).toEqual([expected, expected]);
  });

  afterEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });
  it("не закрывает обязательный вход клавишей Esc", async () => {
    const user = userEvent.setup();
    renderScreen(<App />);
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog", { name: "Введите ключ доступа" })).toBeInTheDocument();
    expect(screen.queryByRole("main")).not.toBeInTheDocument();
  });

  it("проверяет ключ и показывает ошибку при отказе", async () => {
    const user = userEvent.setup();
    mockFetch(
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error_code: "unauthorized", message: "Нет доступа" }), {
          status: 401,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );
    renderScreen(<App />);
    await user.type(screen.getByLabelText("Ключ доступа"), "wrong");
    await user.click(screen.getByRole("button", { name: "Войти" }));
    expect(await screen.findByText("Ключ не подошёл")).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBeNull();
  });
  it("сохраняет подтверждённый ключ и позволяет выйти", async () => {
    const user = userEvent.setup();
    mockFetch(vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    renderScreen(<App />);
    await user.type(screen.getByLabelText("Ключ доступа"), "valid");
    await user.click(screen.getByRole("button", { name: "Войти" }));
    expect(await screen.findByRole("button", { name: "Выйти" })).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBe("valid");
    await user.click(screen.getByRole("button", { name: "Выйти" }));
    expect(screen.getByLabelText("Ключ доступа")).toBeInTheDocument();
    expect(localStorage.getItem("access-key")).toBeNull();
  });
  it("отклоняет короткие и длинные поля", async () => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi.fn();
    mockFetch(fetchMock);
    renderScreen(<App />);
    const category = screen.getByLabelText("Категория");
    const region = screen.getByRole("combobox", { name: "Город или регион" });
    await waitFor(() => {
      expect(region).toBeEnabled();
    });
    fireEvent.change(category, { target: { value: "а" } });
    fireEvent.change(region, { target: { value: "б" } });
    fireEvent.click(screen.getByRole("button", { name: "Найти поставщиков" }));
    expect(screen.getByText("Категория: от 2 до 120 символов")).toBeInTheDocument();
    fireEvent.change(category, { target: { value: "а".repeat(121) } });
    fireEvent.change(region, { target: { value: "б".repeat(81) } });
    fireEvent.click(screen.getByRole("button", { name: "Найти поставщиков" }));
    expect(region).toHaveAccessibleDescription(
      "Выберите город или регион из списка. Регион: от 2 до 80 символов",
    );
    expect(fetchMock).not.toHaveBeenCalled();
  });
  it.each([
    ["говядина охлаждённая", "Екатеринбург"],
    ["замороженные полуфабрикаты", "Казань"],
    ["упаковка для доставки еды", "Москва"],
  ])("пример %s / %s заполняет и отправляет форму", async (category, region) => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi.fn().mockResolvedValue(jsonResponse(completed));
    mockFetch(fetchMock);
    renderScreen(<App />);
    const example = screen.getByRole("button", { name: `${category} / ${region}` });
    await waitFor(() => {
      expect(example).toBeEnabled();
    });
    fireEvent.click(example);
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
    mockFetch(fetchMock);
    renderScreen(
      <>
        <App />
        <Location />
      </>,
    );
    const example = screen.getByRole("button", { name: "говядина охлаждённая / Екатеринбург" });
    await waitFor(() => {
      expect(example).toBeEnabled();
    });
    fireEvent.click(example);
    expect(await screen.findByText(/Найдено 0 поставщиков из 4 сайтов,/)).toBeInTheDocument();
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
    mockFetch(fetchMock);
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByText(/Найдено 0 поставщиков/)).toBeInTheDocument();
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/v1/searches/search-1");
    fireEvent.click(screen.getByRole("button", { name: "Обновить" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Дневной лимит исчерпан");
  });
  it("сбрасывает ключ после 401 при загрузке поиска", async () => {
    localStorage.setItem("access-key", "key");
    mockFetch(
      vi
        .fn()
        .mockResolvedValue(
          jsonResponse({ error_code: "unauthorized", message: "Нет доступа" }, 401),
        ),
    );
    renderScreen(<App />, "/?search=search-1");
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
    mockFetch(
      vi
        .fn()
        .mockImplementation((request: Request) =>
          Promise.resolve(jsonResponse(request.url.endsWith("/failed") ? failed : completed)),
        ),
    );
    renderScreen(<App />, "/?search=failed");
    expect(await screen.findByText("Прошлый результат")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Повторить через/ })).toBeDisabled();
    expect(screen.getAllByText(/Дата результата/)).toHaveLength(2);
  });
  it("предупреждает, если показанный после сбоя прошлый результат тоже неполный", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      id: "failed",
      status: "failed",
      can_refresh: false,
      previous_search_id: completed.id,
      failure: { reason: "stalled", retryable: true, retry_after_seconds: 30 },
    };
    mockFetch((request) =>
      Promise.resolve(
        jsonResponse(
          request.url.endsWith("/failed")
            ? failed
            : { ...completed, unavailable_sources: ["yandex"] },
        ),
      ),
    );
    renderScreen(<App />, "/?search=failed");
    expect(
      await screen.findByText("Результат неполный: не ответил источник Яндекс Поиск"),
    ).toBeInTheDocument();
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
    mockFetch(fetchMock);
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByText("Обработано 1 из 4 сайтов")).toBeInTheDocument();
    expect(screen.getByText(/Найдено 1 поставщик из 4 сайтов,/)).toBeInTheDocument();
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
    mockFetch(fetchMock);
    renderScreen(<App />, "/?search=search-1");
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
  it("фильтрует поставщиков одновременно и сбрасывает фильтры", async () => {
    localStorage.setItem("access-key", "key");
    const withPrice = {
      ...supplier,
      price: { value: "100", source_url: "https://supplier.example/price", evidence_text: "100" },
    };
    const other = {
      ...supplier,
      domain: "other.example",
      name: "Другой поставщик",
      region_match: "other_region" as const,
    };
    mockFetch(
      vi.fn().mockResolvedValue(jsonResponse({ ...completed, suppliers: [withPrice, other] })),
    );
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByText("Показано 2 из 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("switch", { name: "В моём регионе" }));
    fireEvent.click(screen.getByRole("switch", { name: "Есть цена" }));
    expect(screen.getByText("Показано 1 из 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("switch", { name: "Есть документы" }));
    expect(screen.getByText("Под фильтры никто не подошёл.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Сбросить фильтры" }));
    expect(screen.getByText("Показано 2 из 2")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("switch", { name: "Есть мин. заказ" }));
    expect(screen.getByText("Показано 0 из 2")).toBeInTheDocument();
  });
  it("переключает таблицу, сохраняет вид при фильтрации и показывает источники", async () => {
    localStorage.setItem("access-key", "key");
    const withPrice = {
      ...supplier,
      price: { value: "100", source_url: "https://supplier.example/price", evidence_text: "100" },
    };
    mockFetch(vi.fn().mockResolvedValue(jsonResponse({ ...completed, suppliers: [withPrice] })));
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByRole("heading", { name: "Поставщик" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Таблица" }));
    expect(screen.getByRole("link", { name: "Источник: Цена — Поставщик" })).toHaveAttribute(
      "href",
      "https://supplier.example/price",
    );
    expect(screen.getByRole("link", { name: "Источник: Цена — Поставщик" })).toHaveAttribute(
      "target",
      "_blank",
    );
    expect(screen.getByText("100")).toHaveProperty("tagName", "SPAN");
    expect(screen.getAllByText("не нашли на сайте — уточните у поставщика")).toHaveLength(3);
    fireEvent.click(screen.getByRole("switch", { name: "Есть цена" }));
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Поставщик" })).not.toBeInTheDocument();
  });
  it("отправляет отметку и сохраняет состояние при ошибке", async () => {
    localStorage.setItem("access-key", "key");
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(jsonResponse({ ...completed, suppliers: [supplier] }))
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(
        jsonResponse({ error_code: "bad", message: "Не удалось удалить" }, 500),
      );
    mockFetch(fetchMock);
    renderScreen(<App />, "/?search=search-1");
    const toggle = await screen.findByRole("switch", { name: /В шорт-лист: Поставщик/ });
    fireEvent.click(toggle);
    await waitFor(() => {
      expect(toggle).toHaveAttribute("aria-checked", "true");
    });
    expect((fetchMock.mock.calls[1]?.[0] as Request).method).toBe("PUT");
    fireEvent.click(toggle);
    expect(await screen.findByRole("alert")).toHaveTextContent("Не удалось удалить");
    expect(toggle).toHaveAttribute("aria-checked", "true");
    expect((fetchMock.mock.calls[2]?.[0] as Request).method).toBe("DELETE");
  });
  it.each(["В моём регионе", "Есть цена", "Есть мин. заказ", "Есть документы"])(
    "фильтр %s сохраняет подходящего поставщика",
    async (label) => {
      localStorage.setItem("access-key", "key");
      const fact = {
        value: "Условие",
        source_url: "https://supplier.example/terms",
        evidence_text: "Условие",
      };
      const suitable = {
        ...supplier,
        region_match: "delivers" as const,
        price: fact,
        min_order: fact,
        documents: fact,
      };
      const unsuitable = {
        ...supplier,
        domain: "other.example",
        name: "Другой поставщик",
        region_match: "other_region" as const,
      };
      mockFetch(
        vi
          .fn()
          .mockResolvedValue(jsonResponse({ ...completed, suppliers: [suitable, unsuitable] })),
      );
      renderScreen(<App />, "/?search=search-1");
      expect(await screen.findByText("Показано 2 из 2")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("switch", { name: label }));
      expect(screen.getByText("Показано 1 из 2")).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Поставщик" })).toBeInTheDocument();
    },
  );
  it("сохраняет таблицу при обновлении опросом", async () => {
    localStorage.setItem("access-key", "key");
    const running: Search = {
      ...completed,
      status: "running",
      suppliers: [supplier],
      finished_at: null,
    };
    const updated: Search = { ...completed, suppliers: [supplier] };
    mockFetch(
      vi.fn().mockResolvedValueOnce(jsonResponse(running)).mockResolvedValue(jsonResponse(updated)),
    );
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByRole("heading", { name: "Поставщик" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Таблица" }));
    expect(
      await screen.findByRole("button", { name: "Обновить" }, { timeout: 10000 }),
    ).toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Таблица" })).toBeChecked();
  });
  it("показывает нейтральное сообщение при пустом результате без отказавших источников", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      status: "failed",
      failure: { reason: "no_candidates", retryable: true, retry_after_seconds: 0 },
    };
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(failed)));
    renderScreen(<App />, "/?search=search-1");
    expect(
      await screen.findByText(
        "По этому запросу поставщиков не нашли. Измените формулировку категории или выберите соседний регион.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Повторить/ })).not.toBeInTheDocument();
    expect(screen.getByRole("alert")).not.toHaveClass("destructive");
  });

  it("предлагает повтор пустого результата, если источник не ответил", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      status: "failed",
      unavailable_sources: ["yandex"],
      failure: { reason: "no_candidates", retryable: true, retry_after_seconds: 0 },
    };
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(failed)));
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Поставщиков не нашли, потому что источник не ответил: Яндекс Поиск.",
    );
    expect(screen.getByRole("button", { name: "Повторить" })).toBeEnabled();
  });

  it("сохраняет множественное число, если не ответили два источника", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      status: "failed",
      unavailable_sources: ["yandex", "productcenter"],
      failure: { reason: "no_candidates", retryable: true, retry_after_seconds: 0 },
    };
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(failed)));
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Поставщиков не нашли, потому что источники не ответили: Яндекс Поиск, ProductCenter.",
    );
  });

  it("не предлагает повтор при постоянном сбое", async () => {
    localStorage.setItem("access-key", "key");
    const failed: Search = {
      ...completed,
      status: "failed",
      can_refresh: false,
      failure: { reason: "source_rejected", retryable: false, retry_after_seconds: 0 },
    };
    mockFetch(vi.fn().mockResolvedValue(jsonResponse(failed)));
    renderScreen(<App />, "/?search=search-1");
    expect(await screen.findByText("Сервис временно недоступен.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Повторить/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Обновить" })).not.toBeInTheDocument();
  });
});
