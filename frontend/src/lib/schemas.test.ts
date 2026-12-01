import { describe, expect, it } from "vitest";
import { itemFormSchema } from "./schemas";

describe("itemFormSchema", () => {
  it("принимает непустой title", () => {
    expect(itemFormSchema.parse({ title: "  Задача  " })).toEqual({ title: "Задача" });
  });

  it("отклоняет пустой title", () => {
    const result = itemFormSchema.safeParse({ title: "   " });
    expect(result.success).toBe(false);
    if (result.success) {
      throw new Error("ожидали ошибку валидации");
    }
    expect(result.error.issues[0]?.message).toBe("Обязательное поле");
  });

  it("принимает title длиной до лимита бэкенда", () => {
    expect(itemFormSchema.safeParse({ title: "x".repeat(200) }).success).toBe(true);
    expect(itemFormSchema.safeParse({ title: "x".repeat(201) }).success).toBe(false);
  });
});
