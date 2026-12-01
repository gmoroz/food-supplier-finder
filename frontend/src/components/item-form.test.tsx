import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { ItemForm } from "./item-form";

describe("ItemForm", () => {
  it("не вызывает onSubmit при пустом title", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<ItemForm pending={false} onSubmit={onSubmit} />);

    await user.click(screen.getByRole("button", { name: "Добавить" }));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByRole("alert")).toHaveTextContent("Обязательное поле");
    expect(screen.getByRole("textbox", { name: "Название" })).toHaveAttribute(
      "aria-describedby",
      screen.getByRole("alert").id,
    );
  });

  it("передаёт обрезанный title", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<ItemForm pending={false} onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Название"), "  Задача  ");
    await user.click(screen.getByRole("button", { name: "Добавить" }));

    expect(onSubmit).toHaveBeenCalledWith("Задача", expect.any(Function));
  });

  it("сохраняет title, пока создание не подтверждено", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn();
    render(<ItemForm pending={false} onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Название"), "Задача");
    await user.click(screen.getByRole("button", { name: "Добавить" }));

    expect(screen.getByLabelText("Название")).toHaveValue("Задача");
  });

  it("очищает title после подтверждения создания", async () => {
    const user = userEvent.setup();
    const onSubmit = vi.fn((_title: string, onCreated: () => void) => {
      onCreated();
    });
    render(<ItemForm pending={false} onSubmit={onSubmit} />);

    await user.type(screen.getByLabelText("Название"), "Задача");
    await user.click(screen.getByRole("button", { name: "Добавить" }));

    expect(screen.getByLabelText("Название")).toHaveValue("");
  });
});
