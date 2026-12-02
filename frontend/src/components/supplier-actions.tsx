import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button } from "./ui/button";
import { Switch } from "./ui/switch";
import { useState } from "react";
import { saveNote, setShortlist } from "../services/search";
import type { Search, Supplier } from "../services/search";
import { Textarea } from "./ui/textarea";

function useUpdateSupplier() {
  const cache = useQueryClient();
  return (supplier: Supplier, changes: Partial<Supplier>) => {
    const domain = supplier.domain;
    cache.setQueriesData<Search>({ queryKey: ["search"] }, (search) =>
      search
        ? {
            ...search,
            suppliers: search.suppliers.map((supplier) =>
              supplier.domain === domain ? { ...supplier, ...changes } : supplier,
            ),
          }
        : search,
    );
    cache.setQueriesData<Supplier[]>({ queryKey: ["shortlist"] }, (suppliers) => {
      if (!suppliers) return suppliers;
      const updated = suppliers
        .filter((entry) => entry.domain !== domain || changes.in_shortlist !== false)
        .map((entry) => (entry.domain === domain ? { ...entry, ...changes } : entry));
      return changes.in_shortlist === true && !updated.some((entry) => entry.domain === domain)
        ? [...updated, { ...supplier, ...changes }]
        : updated;
    });
  };
}

/** Меняет отметку поставщика и обновляет кэш результатов. */
export function ShortlistToggle({ supplier }: { supplier: Supplier }) {
  const update = useUpdateSupplier();
  const mutation = useMutation({
    mutationFn: (selected: boolean) => setShortlist(supplier.domain, selected),
    onSuccess: (_, selected) => {
      update(supplier, { in_shortlist: selected });
    },
  });
  return (
    <div>
      <label className="flex items-center gap-2">
        <Switch
          aria-label={`В шорт-лист: ${supplier.name}`}
          checked={supplier.in_shortlist}
          disabled={mutation.isPending}
          onCheckedChange={(selected) => {
            mutation.mutate(selected);
          }}
        />
        В шорт-лист
      </label>
      {mutation.isError ? <p role="alert">{mutation.error.message}</p> : null}
    </div>
  );
}

/** Редактирует и сохраняет заметку поставщика. */
export function SupplierNote({
  supplier,
  compact = false,
}: {
  supplier: Supplier;
  compact?: boolean;
}) {
  const [text, setText] = useState(supplier.note ?? "");
  const [isEditing, setIsEditing] = useState(!compact);
  const update = useUpdateSupplier();
  const mutation = useMutation({
    mutationFn: (savedText: string) => saveNote(supplier.domain, savedText),
    onSuccess: (_, savedText) => {
      update(supplier, { note: savedText || null });
      if (compact) setIsEditing(false);
    },
  });
  return (
    <div className="grid gap-2">
      {compact && supplier.note ? <p className="whitespace-pre-wrap">{supplier.note}</p> : null}
      {isEditing ? (
        <>
          <label className="grid gap-1">
            Заметка
            <Textarea
              autoFocus
              maxLength={2000}
              disabled={mutation.isPending}
              value={text}
              onChange={(event) => {
                setText(event.target.value);
                mutation.reset();
              }}
            />
          </label>
          <span className="text-sm text-muted-foreground">{text.length} / 2000</span>
          <div className="flex flex-wrap gap-2">
            <Button
              onClick={() => {
                mutation.mutate(text);
              }}
              type="button"
              className="w-fit"
              disabled={mutation.isPending}
            >
              Сохранить
            </Button>
            {compact ? (
              <Button
                onClick={() => {
                  setIsEditing(false);
                }}
                type="button"
                variant="outline"
                disabled={mutation.isPending}
              >
                Свернуть редактор заметки
              </Button>
            ) : null}
          </div>
        </>
      ) : (
        <Button
          onClick={() => {
            setIsEditing(true);
          }}
          type="button"
          variant="outline"
          className="w-fit"
        >
          {supplier.note ? "Изменить" : "Добавить заметку"}
        </Button>
      )}
      {mutation.isSuccess ? <p>Сохранено</p> : null}
      {mutation.isError ? <p role="alert">{mutation.error.message}</p> : null}
    </div>
  );
}
