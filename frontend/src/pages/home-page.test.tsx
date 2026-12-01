import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { renderScreen } from "../test/render-screen";
import { HomePage } from "./home-page";

function healthResponse(body: unknown) {
  return Promise.resolve(new Response(JSON.stringify(body)));
}

describe("HomePage", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("показывает состояние сервера из GET /health", async () => {
    const fetchMock = vi.fn().mockImplementation(() => healthResponse({ status: "ok" }));
    vi.stubGlobal("fetch", fetchMock);
    renderScreen(<HomePage />);
    expect(screen.getByText("Проверяем сервер…")).toBeInTheDocument();
    expect(await screen.findByText("Сервер: ok")).toBeInTheDocument();
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/health");
  });

  it("показывает запасной текст, если в ответе нет status", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(() => healthResponse({})),
    );
    renderScreen(<HomePage />);
    expect(await screen.findByText("Сервер: неизвестно")).toBeInTheDocument();
  });

  it("после ошибки сообщает о недоступности и восстанавливается по кнопке", async () => {
    const user = userEvent.setup();
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValueOnce(new Response("down", { status: 503 }))
        .mockImplementation(() => healthResponse({ status: "ok" })),
    );
    renderScreen(<HomePage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Сервер недоступен.");
    await user.click(screen.getByRole("button", { name: "Проверить снова" }));
    expect(await screen.findByText("Сервер: ok")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
});
