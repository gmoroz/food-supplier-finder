import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { expect, it } from "vitest";
import { App } from "./app";

it("показывает 404 и навигацию для неизвестного пути", () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/unknown"]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  );
  expect(screen.getByRole("heading", { name: "Страница не найдена" })).toBeInTheDocument();
  expect(screen.getByRole("dialog", { name: "Введите ключ доступа" })).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Главная" })).toHaveAttribute("href", "/");
});
