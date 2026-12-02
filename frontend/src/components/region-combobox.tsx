import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Input } from "./ui/input";
import type { Region } from "../services/search";
import { matchingRegions, normalizeRegion } from "../lib/regions";

function RegionOptions({
  id,
  options,
  active,
  choose,
}: {
  id: string;
  options: Region[];
  active: number;
  choose: (region: Region) => void;
}) {
  const list = useRef<HTMLUListElement>(null);
  useEffect(() => {
    const container = list.current;
    const option = container?.children[active];
    if (!container || !(option instanceof HTMLElement)) return;
    const top = option.offsetTop;
    const bottom = top + option.offsetHeight;
    container.scrollTop = Math.max(
      bottom - container.clientHeight,
      Math.min(top, container.scrollTop),
    );
  }, [active]);
  return (
    <ul
      ref={list}
      id={`${id}-list`}
      aria-label="Города и регионы"
      role="listbox"
      className="absolute top-full z-10 max-h-72 w-full overflow-auto rounded-md border border-border bg-card p-1 shadow-md"
    >
      {options.length ? (
        options.map((region, index) => (
          <li
            id={`${id}-option-${String(index)}`}
            role="option"
            aria-selected={index === active}
            aria-label={region.region ? `${region.name} ${region.region}` : region.name}
            key={`${region.name}:${region.region ?? ""}`}
            className="cursor-pointer rounded p-2 hover:bg-muted aria-selected:bg-accent aria-selected:outline-2 aria-selected:-outline-offset-2 aria-selected:outline-ring"
            onPointerDown={(event) => {
              event.preventDefault();
            }}
            onClick={() => {
              choose(region);
            }}
          >
            <span className="block">{region.name}</span>
            {region.region ? (
              <span className="block text-sm text-muted-foreground">{region.region}</span>
            ) : null}
          </li>
        ))
      ) : (
        <li
          role="option"
          aria-disabled="true"
          aria-selected="false"
          className="p-2 text-sm text-muted-foreground"
        >
          Ничего не нашли — выберите город или регион из списка
        </li>
      )}
    </ul>
  );
}

interface RegionComboboxProps {
  regions: Region[];
  value: string;
  onChange: (value: string) => void;
  error: string;
  disabled: boolean;
}

/** Показывает варианты региона и позволяет выбрать их клавиатурой или нажатием. */
export function RegionCombobox({ regions, value, onChange, error, disabled }: RegionComboboxProps) {
  const id = useId();
  const [active, setActive] = useState<number | null>(null);
  const open = active !== null;
  const names = useMemo(
    () => regions.map((region) => ({ region, name: normalizeRegion(region.name) })),
    [regions],
  );
  const options = matchingRegions(names, normalizeRegion(value));
  function choose(region: Region) {
    onChange(region.name);
    setActive(null);
  }
  return (
    <div className="grid min-w-0 gap-2">
      <label className="text-sm font-medium" htmlFor={id}>
        Город или регион
      </label>
      <div className="relative min-w-0">
        <Input
          id={id}
          disabled={disabled}
          role="combobox"
          aria-expanded={open}
          aria-controls={open ? `${id}-list` : undefined}
          aria-autocomplete="list"
          aria-activedescendant={
            active !== null && options[active] ? `${id}-option-${String(active)}` : undefined
          }
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : undefined}
          value={value}
          placeholder="Например, Казань"
          onFocus={() => {
            setActive(-1);
          }}
          onBlur={() => {
            setActive(null);
          }}
          onChange={(event) => {
            onChange(event.target.value);
            setActive(-1);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown" || event.key === "ArrowUp") {
              event.preventDefault();
              const step = event.key === "ArrowDown" ? 1 : -1;
              setActive((current) =>
                current == null || current < 0
                  ? step === 1
                    ? 0
                    : options.length - 1
                  : Math.max(0, Math.min(current + step, options.length - 1)),
              );
            }
            const selected = options[Math.max(0, active ?? 0)];
            if (event.key === "Enter" && open && selected) {
              event.preventDefault();
              choose(selected);
            }
            if (event.key === "Escape" && open) {
              event.preventDefault();
              setActive(null);
            }
          }}
        />
        {open ? <RegionOptions id={id} options={options} active={active} choose={choose} /> : null}
      </div>
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : null}
    </div>
  );
}
