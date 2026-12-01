import { afterEach, describe, expect, it, vi } from "vitest";
import { apiResult, ApiError } from "./http";
import { createItem, getItem, listItems } from "./items";
import { pendingResponse } from "../test/pending-response";

describe("apiRequest", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("прерывает зависший запрос по дедлайну, отличая таймаут от API-ошибки", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => pendingResponse(request.signal)),
    );
    const pending = listItems().catch((error: unknown) => error);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(await pending).toMatchObject({
      name: "TimeoutError",
      message: "Сервер не ответил вовремя. Попробуй ещё раз.",
    });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("пробрасывает отмену запроса и очищает дедлайн", async () => {
    vi.useFakeTimers();
    const controller = new AbortController();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) => pendingResponse(request.signal)),
    );
    const pending = listItems(20, 0, controller.signal).catch((error: unknown) => error);
    controller.abort();
    expect(await pending).toMatchObject({ name: "AbortError" });
    expect(vi.getTimerCount()).toBe(0);
  });

  it("ограничивает дедлайном чтение тела ответа", async () => {
    vi.useFakeTimers();
    vi.stubGlobal(
      "fetch",
      vi.fn((request: Request) =>
        Promise.resolve({
          ok: true,
          status: 200,
          headers: new Headers(),
          text: () => pendingResponse(request.signal),
        }),
      ),
    );
    const pending = listItems().catch((error: unknown) => error);
    await vi.advanceTimersByTimeAsync(10_000);
    expect(await pending).toMatchObject({ name: "TimeoutError" });
  });

  it("возвращает undefined при успешном ответе 204 без тела", async () => {
    await expect(
      apiResult<undefined>(() =>
        Promise.resolve({
          data: undefined,
          error: undefined,
          response: new Response(null, { status: 204 }),
        }),
      ),
    ).resolves.toBeUndefined();
  });

  it("возвращает JSON при успешном ответе", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ id: 1, title: "A" }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    await expect(getItem(1)).resolves.toMatchObject({
      id: 1,
      title: "A",
    });
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toMatchObject({
      method: "GET",
      url: "http://localhost:3000/api/v1/items/1",
    });
  });

  it("бросает ApiError с кодом из тела", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error_code: "not_found", message: "Нет записи" }), {
          status: 404,
          headers: { "Content-Type": "application/json" },
        }),
      ),
    );

    const error = await getItem(1).catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, errorCode: "not_found", message: "Нет записи" });
    expect(vi.mocked(fetch).mock.calls[0]?.[0]).toMatchObject({
      method: "GET",
      url: "http://localhost:3000/api/v1/items/1",
    });
  });

  it("бросает ApiError с запасным текстом при не-JSON ошибке", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response("broken", { status: 502, statusText: "Bad Gateway" })),
    );

    const error = await listItems().catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({
      status: 502,
      errorCode: "request_failed",
      message: "Ошибка запроса (502)",
    });
  });

  it("ставит Content-Type при теле запроса", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await createItem({ title: "A" });
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(request.headers.get("Content-Type")).toBe("application/json");
  });
});
