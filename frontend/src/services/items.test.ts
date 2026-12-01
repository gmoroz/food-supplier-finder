import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "./http";
import { createItem, deleteItem, listItems } from "./items";

const sampleItem = {
  id: 1,
  title: "A",
  description: "",
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

describe("itemsService", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("listItems ходит в GET /api/v1/items и возвращает {items, total}", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ items: [sampleItem], total: 1 }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(listItems()).resolves.toEqual({ items: [sampleItem], total: 1 });
    expect(fetchMock).toHaveBeenCalledOnce();
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/v1/items");
    expect(new URL(request.url).searchParams.toString()).toBe("limit=20&offset=0");
  });

  it("deleteItem отправляет DELETE и считает 204 успешным пустым ответом", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(deleteItem(21)).resolves.toBeUndefined();
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/v1/items/21");
    expect(request.method).toBe("DELETE");
  });

  it("deleteItem преобразует 404 в ApiError", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ error_code: "not_found", message: "Нет записи" }), {
          status: 404,
        }),
      ),
    );

    const error = await deleteItem(21).catch((caught: unknown) => caught);
    expect(error).toBeInstanceOf(ApiError);
    expect(error).toMatchObject({ status: 404, errorCode: "not_found", message: "Нет записи" });
  });

  it("createItem отправляет JSON в POST /api/v1/items", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify(sampleItem), {
        status: 201,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(createItem({ title: "B" })).resolves.toEqual(sampleItem);
    const request = fetchMock.mock.calls[0]?.[0] as Request;
    expect(new URL(request.url).pathname).toBe("/api/v1/items");
    expect(request.method).toBe("POST");
    expect(await request.json()).toEqual({ title: "B" });
  });
});
