import { useId } from "react";

export type SupplierView = "cards" | "table";

const views = [
  ["cards", "Карточки"],
  ["table", "Таблица"],
] as const;

/** Переключает карточки и таблицу нативной группой радиокнопок. */
export function SupplierViewSelector({
  view,
  onChange,
}: {
  view: SupplierView;
  onChange: (view: SupplierView) => void;
}) {
  const id = useId();
  return (
    <fieldset
      className="flex w-fit gap-1 rounded-lg border border-border bg-card p-1"
      aria-label="Вид выдачи"
    >
      {views.map(([value, label]) => (
        <label key={value} className="cursor-pointer">
          <input
            type="radio"
            name={id}
            className="peer sr-only"
            checked={view === value}
            onChange={() => {
              onChange(value);
            }}
          />
          <span className="block rounded-md px-3 py-1.5 text-sm font-medium hover:bg-muted peer-checked:bg-accent peer-checked:text-primary peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-ring">
            {label}
          </span>
        </label>
      ))}
    </fieldset>
  );
}
