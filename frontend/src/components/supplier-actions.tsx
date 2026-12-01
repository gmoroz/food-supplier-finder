import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Button, Switch } from "glisse";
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
export function SupplierNote({ supplier }: { supplier: Supplier }) {
  const [text, setText] = useState(supplier.note ?? "");
  const update = useUpdateSupplier();
  const mutation = useMutation({
    mutationFn: (savedText: string) => saveNote(supplier.domain, savedText),
    onSuccess: (_, savedText) => {
      update(supplier, { note: savedText || null });
    },
  });
  return (
    <div className="grid gap-2">
      <label className="grid gap-1">
        Заметка
        <Textarea
          maxLength={2000}
          disabled={mutation.isPending}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            mutation.reset();
          }}
        />
      </label>
      <span>{text.length} / 2000</span>
      <Button
        onClick={() => {
          mutation.mutate(text);
        }}
        loading={mutation.isPending}
      >
        Сохранить
      </Button>
      {mutation.isSuccess ? <p>Сохранено</p> : null}
      {mutation.isError ? <p role="alert">{mutation.error.message}</p> : null}
    </div>
  );
}
