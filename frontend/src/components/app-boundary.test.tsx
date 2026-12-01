import { render, screen } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { AppBoundary } from "./app-boundary";

function BrokenScreen(): never {
  throw new Error("ошибка экрана");
}

it("показывает понятное сообщение при ошибке рендера", () => {
  const log = vi.spyOn(console, "error").mockImplementation(() => undefined);
  try {
    render(
      <AppBoundary>
        <BrokenScreen />
      </AppBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("Не удалось показать страницу");
  } finally {
    log.mockRestore();
  }
});
