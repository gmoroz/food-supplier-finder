import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../app";
import { pendingResponse } from "../test/pending-response";
import { renderScreen } from "../test/render-screen";

function renderPage() {
  return renderScreen(<App />);
}

describe("ItemsPage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("переключает страницы и возвращается к предыдущей", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        const offset = new URL(request.url).searchParams.get("offset");
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: offset === "20" ? 21 : 1,
                  title: offset === "20" ? "Вторая страница" : "Первая страница",
                  description: "",
                  created_at: "2026-01-01T00:00:00Z",
                  updated_at: "2026-01-01T00:00:00Z",
                },
              ],
              total: 21,
            }),
          ),
        );
      }),
    );
    renderPage();
    expect(await screen.findByText("Первая страница")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Назад" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Далее" }));
    expect(await screen.findByText("Вторая страница")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Далее" })).toBeDisabled();
    expect(screen.getByText("Страница 2 из 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Назад" }));
    expect(await screen.findByText("Первая страница")).toBeInTheDocument();
  });

  it("после таймаута разблокирует форму и сохраняет введённый текст", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        if (request.method !== "POST") {
          return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0 })));
        }
        return pendingResponse(request.signal);
      }),
    );
    renderPage();
    await user.type(screen.getByLabelText("Название"), "Не терять");
    vi.useFakeTimers();
    try {
      fireEvent.click(screen.getByRole("button", { name: "Добавить" }));
      await act(async () => {
        await vi.advanceTimersByTimeAsync(1);
      });
      expect(screen.getByRole("button", { name: "Сохраняем…" })).toBeDisabled();
      await act(async () => {
        await vi.advanceTimersByTimeAsync(10_001);
      });
    } finally {
      vi.useRealTimers();
    }
    expect(await screen.findByRole("alert")).toHaveTextContent("Сервер не ответил вовремя");
    expect(screen.getByRole("button", { name: "Добавить" })).toBeEnabled();
    expect(screen.getByLabelText("Название")).toHaveValue("Не терять");
  });

  it("отменяет HTTP-запрос списка при размонтировании страницы", () => {
    let requestSignal: AbortSignal | null | undefined;
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        requestSignal = request.signal;
        return pendingResponse(request.signal);
      }),
    );
    const { unmount } = renderPage();
    unmount();
    expect(requestSignal?.aborted).toBe(true);
  });

  it("показывает список с сервера", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            items: [
              {
                id: 1,
                title: "Первый",
                description: "",
                created_at: "2026-01-01T00:00:00Z",
                updated_at: "2026-01-01T00:00:00Z",
              },
            ],
            total: 1,
          }),
          {
            status: 200,
            headers: { "Content-Type": "application/json" },
          },
        ),
      ),
    );

    renderPage();

    expect(await screen.findByText("Первый")).toBeInTheDocument();
  });

  it("показывает ошибку списка с сервера", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error_code: "server_error", message: "Сервер недоступен" }), {
          status: 500,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("Не удалось выполнить запрос");
  });

  it("объясняет конфликт создания, сохраняя введённое название", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) =>
        Promise.resolve(
          request.method === "POST"
            ? new Response(JSON.stringify({ error_code: "conflict", message: "Conflict" }), {
                status: 409,
                headers: { "Content-Type": "application/json" },
              })
            : new Response(JSON.stringify({ items: [], total: 0 })),
        ),
      ),
    );
    renderPage();
    await user.type(screen.getByLabelText("Название"), "Задача");
    await user.click(screen.getByRole("button", { name: "Добавить" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("конфликт");
    expect(screen.getByLabelText("Название")).toHaveValue("Задача");
  });

  it("привязывает ошибку сервера к указанному полю", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) =>
        Promise.resolve(
          request.method === "POST"
            ? new Response(
                JSON.stringify({
                  error_code: "validation_error",
                  message: "Invalid",
                  field: "title",
                }),
                { status: 422 },
              )
            : new Response(JSON.stringify({ items: [], total: 0 })),
        ),
      ),
    );
    renderPage();
    await user.type(screen.getByRole("textbox", { name: "Название" }), "Задача");
    await user.click(screen.getByRole("button", { name: "Добавить" }));
    const error = await screen.findByRole("alert");
    expect(error).toHaveTextContent("Проверьте название");
    expect(screen.getByRole("textbox", { name: "Название" })).toHaveAttribute(
      "aria-describedby",
      error.id,
    );
    await user.type(screen.getByRole("textbox", { name: "Название" }), "!");
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("показывает ошибку сети", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Failed to fetch")));

    renderPage();

    expect(await screen.findByRole("alert")).toHaveTextContent("Не удалось связаться с сервером");
  });

  it("показывает созданный элемент при заполненной первой странице", async () => {
    const user = userEvent.setup();
    let created = false;
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        if (request.method === "POST") {
          created = true;
          return Promise.resolve(
            new Response(JSON.stringify({ id: 21, title: "Новый" }), { status: 201 }),
          );
        }
        const offset = new URL(request.url).searchParams.get("offset");
        const items =
          offset === "20" && created ? [{ id: 21, title: "Новый" }] : [{ id: 1, title: "Первый" }];
        return Promise.resolve(new Response(JSON.stringify({ items, total: created ? 21 : 20 })));
      }),
    );
    renderPage();
    await screen.findByText("Первый");
    await user.type(screen.getByLabelText("Название"), "Новый");
    await user.click(screen.getByRole("button", { name: "Добавить" }));
    expect(await screen.findByRole("heading", { name: "Новый" })).toBeInTheDocument();
  });

  it("показывает созданную запись при недоступности обновления списка", async () => {
    const user = userEvent.setup();
    let created = false;
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => {
        if (request.method === "POST") {
          created = true;
          return Promise.resolve(
            new Response(
              JSON.stringify({
                id: 21,
                title: "Созданный",
                description: "",
                created_at: "",
                updated_at: "",
              }),
              { status: 201 },
            ),
          );
        }
        if (created) return Promise.reject(new TypeError("Failed to fetch"));
        return Promise.resolve(new Response(JSON.stringify({ items: [], total: 0 })));
      }),
    );
    renderScreen(<App />);
    await screen.findByText("Список пуст.");
    await user.type(screen.getByRole("textbox", { name: "Название" }), "Созданный");
    await user.click(screen.getByRole("button", { name: "Добавить" }));
    expect(await screen.findByRole("heading", { name: "Созданный" })).toBeInTheDocument();
  });

  it("создаёт элемент через форму", async () => {
    const user = userEvent.setup();
    const emptyList = JSON.stringify({ items: [], total: 0 });
    const singleList = JSON.stringify({
      items: [
        {
          id: 2,
          title: "Новый",
          description: "",
          created_at: "2026-01-01T00:00:00Z",
          updated_at: "2026-01-01T00:00:00Z",
        },
      ],
      total: 1,
    });
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(emptyList, {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            id: 2,
            title: "Новый",
            description: "",
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          }),
          {
            status: 201,
            headers: { "Content-Type": "application/json" },
          },
        ),
      )
      .mockResolvedValueOnce(
        new Response(singleList, {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      );
    vi.stubGlobal("fetch", fetchMock);

    renderPage();
    await screen.findByRole("button", { name: "Добавить" });

    await user.type(screen.getByLabelText("Название"), "Новый");
    await user.click(screen.getByRole("button", { name: "Добавить" }));

    await waitFor(() => {
      expect(screen.getByText("Новый")).toBeInTheDocument();
    });
  });
});
