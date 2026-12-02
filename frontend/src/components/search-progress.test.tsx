import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Search } from "../services/search";
import { SearchProgress } from "./search-progress";

const running: Search = {
  id: "search-1",
  category: "молочная продукция",
  region: "Новосибирск",
  status: "running",
  failure: null,
  created_at: "2026-01-01T10:00:00Z",
  finished_at: null,
  can_refresh: false,
  progress: {
    sites_total: 0,
    sites_processed: 0,
    suppliers_found: 0,
    not_suppliers: 0,
    failed_sites: 0,
  },
  suppliers: [],
  unavailable_sources: [],
  previous_search_id: null,
};

describe("прогресс поиска", () => {
  it("пока сайты не найдены, показывает поиск сайтов вместо нулевых счётчиков", () => {
    render(<SearchProgress search={running} />);
    expect(screen.getByText("Ищем сайты поставщиков…")).toBeInTheDocument();
    expect(screen.queryByText(/из 0 сайтов/)).not.toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
  });

  it("после выдачи источников показывает обработанные сайты и счётчики", () => {
    const progress = { ...running.progress, sites_total: 20, sites_processed: 1 };
    render(<SearchProgress search={{ ...running, progress }} />);
    expect(screen.getByText("Обработано 1 из 20 сайтов")).toBeInTheDocument();
    expect(screen.getByRole("progressbar", { name: "Прогресс поиска" })).toBeInTheDocument();
    expect(screen.getByText(/Найдено 0 поставщиков из 20 сайтов,/)).toBeInTheDocument();
  });
});
