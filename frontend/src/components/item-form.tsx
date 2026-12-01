import { useId, useState, type SubmitEventHandler } from "react";
import { itemFormSchema } from "../lib/schemas";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Label } from "./ui/label";

type ItemFormProps = {
  pending: boolean;
  serverError?: string | undefined;
  onEdit?: (() => void) | undefined;
  // onCreated вызывается после успешного создания: до него введённый title не теряется.
  onSubmit: (title: string, onCreated: () => void) => void;
};

/** Форма создания элемента с валидацией Zod. */
export function ItemForm({ pending, onSubmit, serverError, onEdit }: ItemFormProps) {
  const inputId = useId();
  const errorId = useId();
  const [title, setTitle] = useState("");
  const [error, setError] = useState<string | null>(null);
  const fieldError = error ?? serverError;

  const submit: SubmitEventHandler<HTMLFormElement> = (event) => {
    event.preventDefault();
    const parsed = itemFormSchema.safeParse({ title });
    if (!parsed.success) {
      setError(parsed.error.issues[0]?.message ?? "Проверьте форму");
      return;
    }
    setError(null);
    onSubmit(parsed.data.title, () => {
      setTitle("");
    });
  };

  return (
    <form className="grid gap-3" onSubmit={submit}>
      <Label htmlFor={inputId}>Название</Label>
      <Input
        id={inputId}
        value={title}
        onChange={(event) => {
          setTitle(event.target.value);
          setError(null);
          onEdit?.();
        }}
        disabled={pending}
        autoComplete="off"
        aria-invalid={Boolean(fieldError)}
        aria-describedby={fieldError ? errorId : undefined}
      />
      {fieldError ? (
        <p id={errorId} className="text-sm text-destructive" role="alert">
          {fieldError}
        </p>
      ) : null}
      <Button type="submit" disabled={pending}>
        {pending ? "Сохраняем…" : "Добавить"}
      </Button>
    </form>
  );
}
