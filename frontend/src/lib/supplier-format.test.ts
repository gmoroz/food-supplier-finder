import { describe, expect, it } from "vitest";
import { formatRussianCount } from "./supplier-format";

describe("formatRussianCount", () => {
  it.each([
    [1, "поставщик"],
    [2, "поставщика"],
    [5, "поставщиков"],
    [11, "поставщиков"],
    [21, "поставщик"],
    [0, "поставщиков"],
  ])("склоняет существительное для числа %i", (count, expected) => {
    expect(formatRussianCount(count, "поставщик", "поставщика", "поставщиков")).toBe(
      `${String(count)} ${expected}`,
    );
  });
});
