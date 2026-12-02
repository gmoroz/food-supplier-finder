import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { App } from "../app";
import { renderScreen } from "../test/render-screen";
import { supplier } from "../test/supplier-fixture";

const download = vi.hoisted(() => vi.fn().mockResolvedValue(undefined));
vi.mock("write-excel-file/browser", () => ({ default: () => ({ toFile: download }) }));

afterEach(() => {
  download.mockClear();
  localStorage.clear();
  vi.unstubAllGlobals();
});

it("открывает шорт-лист и снимает отметку", async () => {
  localStorage.setItem("access-key", "key");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((request: Request) =>
      Promise.resolve(
        request.method === "GET"
          ? new Response(JSON.stringify([{ ...supplier, in_shortlist: true }]), {
              headers: { "Content-Type": "application/json" },
            })
          : new Response(null, { status: 204 }),
      ),
    ),
  );
  renderScreen(<App />, "/shortlist");
  expect(await screen.findByRole("heading", { name: "Поставщик" })).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Скачать Excel" }));
  await waitFor(() => {
    expect(download).toHaveBeenCalledWith(
      expect.stringMatching(/^shortlist-\d{4}-\d{2}-\d{2}\.xlsx$/),
    );
  });
  expect(screen.getByRole("link", { name: "Сайт" })).toHaveAttribute("href", supplier.site_url);
  fireEvent.click(screen.getByRole("radio", { name: "Таблица" }));
  expect(screen.getByRole("table")).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Поставщик" })).toHaveAttribute(
    "href",
    supplier.site_url,
  );
  fireEvent.click(screen.getByRole("switch", { name: /шорт-лист/i }));
  expect(await screen.findByText(/шорт-лист пуст/i)).toBeInTheDocument();
});

it("пустой шорт-лист ведёт на поиск", async () => {
  localStorage.setItem("access-key", "key");
  vi.stubGlobal(
    "fetch",
    vi
      .fn()
      .mockResolvedValue(new Response("[]", { headers: { "Content-Type": "application/json" } })),
  );
  renderScreen(<App />, "/shortlist");
  expect(await screen.findByText(/шорт-лист пуст/i)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "поиске" })).toHaveAttribute("href", "/");
  expect(screen.getByRole("button", { name: "Скачать Excel" })).toBeDisabled();
});

it("401 при загрузке открывает вход", async () => {
  localStorage.setItem("access-key", "key");
  const denied = new Response(null, { status: 401 });
  vi.stubGlobal("fetch", vi.fn().mockResolvedValue(denied));
  renderScreen(<App />, "/shortlist");
  expect(await screen.findByRole("dialog", { name: "Введите ключ доступа" })).toBeInTheDocument();
  expect(localStorage.getItem("access-key")).toBeNull();
});

it("показывает действующие веса из ответа", async () => {
  localStorage.setItem("access-key", "key");
  vi.stubGlobal(
    "fetch",
    vi.fn().mockImplementation((request: Request) =>
      Promise.resolve(
        new Response(
          JSON.stringify(
            request.url.endsWith("/regions") || request.url.endsWith("/searches")
              ? []
              : {
                  weights: {
                    relevance: 47,
                    region: 2,
                    contacts: 3,
                    terms: 4,
                    legal: 5,
                    documents: 6,
                  },
                },
          ),
          { headers: { "Content-Type": "application/json" } },
        ),
      ),
    ),
  );
  renderScreen(<App />);
  fireEvent.click(screen.getByRole("button", { name: "Как это работает" }));
  expect(await screen.findByText("47")).toBeInTheDocument();
  expect(screen.getByText(/ProductCenter/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: "Закрыть" }));
  await waitFor(() => {
    expect(screen.queryByRole("dialog", { name: "Как это работает" })).not.toBeInTheDocument();
  });
});

it("сохраняет и удаляет заметку, сохраняя текст при ошибке", async () => {
  localStorage.setItem("access-key", "key");
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(
      new Response(JSON.stringify([{ ...supplier, in_shortlist: true }]), {
        headers: { "Content-Type": "application/json" },
      }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(
      new Response(JSON.stringify({ error_code: "bad", message: "Ошибка сохранения" }), {
        status: 422,
        headers: { "Content-Type": "application/json" },
      }),
    )
    .mockResolvedValueOnce(new Response(null, { status: 204 }));
  vi.stubGlobal("fetch", fetchMock);
  renderScreen(<App />, "/shortlist");
  fireEvent.click(await screen.findByRole("button", { name: "Добавить заметку" }));
  const note = await screen.findByRole("textbox", { name: "Заметка" });
  expect(note).toHaveAttribute("maxlength", "2000");
  fireEvent.change(note, { target: { value: "Текст" } });
  fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
  expect(await screen.findByText("Сохранено")).toBeInTheDocument();
  const request = fetchMock.mock.calls[1]?.[0] as Request;
  expect(request.method).toBe("PUT");
  expect(await request.clone().json()).toEqual({ text: "Текст" });
  fireEvent.click(screen.getByRole("button", { name: "Изменить" }));
  const editedNote = await screen.findByRole("textbox", { name: "Заметка" });
  fireEvent.change(editedNote, { target: { value: "Новый текст" } });
  fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("Ошибка сохранения");
  expect(editedNote).toHaveValue("Новый текст");
  fireEvent.change(editedNote, { target: { value: "" } });
  fireEvent.click(screen.getByRole("button", { name: "Сохранить" }));
  expect(await screen.findByText("Сохранено")).toBeInTheDocument();
  const deletion = fetchMock.mock.calls[3]?.[0] as Request;
  expect(await deletion.clone().json()).toEqual({ text: "" });
});
