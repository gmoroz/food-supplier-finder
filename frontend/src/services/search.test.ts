import { afterEach, describe, expect, it, vi } from "vitest";
import { checkAccess, createSearch, getSearch } from "./search";

describe("поисковый API", () => {
  afterEach(() => {
    localStorage.clear();
    vi.unstubAllGlobals();
  });

  it("передаёт ключ заголовком при проверке и запросах поиска", async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(null, { status: 204 }));
    vi.stubGlobal("fetch", fetchMock);
    localStorage.setItem("access-key", "saved-key");
    await checkAccess("new-key");
    await createSearch({ category: "мясо", region: "Казань", refresh: true });
    await getSearch("123");
    const requests = fetchMock.mock.calls.map(([request]) => request as Request);
    expect(requests.map((request) => request.headers.get("X-Access-Key"))).toEqual([
      "new-key",
      "saved-key",
      "saved-key",
    ]);
    expect(requests.map((request) => new URL(request.url).pathname)).toEqual([
      "/api/v1/access",
      "/api/v1/searches",
      "/api/v1/searches/123",
    ]);
    expect(await requests[1]?.clone().json()).toEqual({
      category: "мясо",
      region: "Казань",
      refresh: true,
    });
  });

  it("передаёт сообщение сервера при ограничении", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(
            JSON.stringify({ error_code: "daily_limit_exceeded", message: "Лимит исчерпан" }),
            { status: 429, headers: { "Content-Type": "application/json" } },
          ),
        ),
    );
    await expect(
      createSearch({ category: "мясо", region: "Казань", refresh: false }),
    ).rejects.toMatchObject({ status: 429, message: "Лимит исчерпан" });
  });
});
