import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { ItemForm } from "../components/item-form";
import { Button } from "../components/ui/button";
import { Alert } from "../components/ui/alert";
import { ApiError } from "../services/http";
import { createItem, listItems } from "../services/items";

const PAGE_SIZE = 20;

/** Экран списка элементов и формы создания. */
export function ItemsPage() {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const [page, setPage] = useState(0);
  const itemsQuery = useQuery({
    queryKey: ["items", page],
    queryFn: ({ signal }) => listItems(PAGE_SIZE, page * PAGE_SIZE, signal),
  });
  const pageCount = Math.max(1, Math.ceil((itemsQuery.data?.total ?? 0) / PAGE_SIZE));
  const createMutation = useMutation({
    mutationFn: createItem,
    onSuccess: (created) => {
      queryClient.setQueryData(["item", created.id], created);
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      void navigate(`/items/${String(created.id)}`);
    },
  });

  const titleError =
    createMutation.error instanceof ApiError &&
    createMutation.error.status === 422 &&
    createMutation.error.field === "title";
  const errorMessage =
    getErrorMessage(itemsQuery.error) ??
    (titleError ? null : getErrorMessage(createMutation.error));

  return (
    <main className="mx-auto grid max-w-lg gap-6 p-6">
      <header>
        <h1 className="text-2xl font-bold">Элементы</h1>
        <p className="text-sm text-muted-foreground">Создавайте и просматривайте элементы.</p>
      </header>

      <ItemForm
        pending={createMutation.isPending}
        serverError={titleError ? "Проверьте название и попробуйте снова." : undefined}
        onEdit={createMutation.reset}
        onSubmit={(title, onCreated) => {
          createMutation.mutate({ title }, { onSuccess: onCreated });
        }}
      />

      {errorMessage ? <Alert variant="destructive">{errorMessage}</Alert> : null}

      {itemsQuery.isLoading ? <p>Загрузка…</p> : null}

      {itemsQuery.isSuccess && itemsQuery.data.items.length === 0 ? <p>Список пуст.</p> : null}
      <ul className="grid gap-2">
        {(itemsQuery.data?.items ?? []).map((item) => (
          <li key={item.id} className="rounded border border-border px-3 py-2">
            <Link to={`/items/${String(item.id)}`}>{item.title}</Link>
          </li>
        ))}
      </ul>
      <nav aria-label="Страницы элементов" className="flex items-center justify-between gap-3">
        <Button
          type="button"
          variant="outline"
          disabled={page === 0 || itemsQuery.isFetching}
          onClick={() => {
            setPage((current) => current - 1);
          }}
        >
          Назад
        </Button>
        <span aria-live="polite">
          Страница {page + 1} из {pageCount}
        </span>
        <Button
          type="button"
          variant="outline"
          disabled={page + 1 >= pageCount || itemsQuery.isFetching}
          onClick={() => {
            setPage((current) => current + 1);
          }}
        >
          Далее
        </Button>
      </nav>
    </main>
  );
}

function getErrorMessage(error: unknown): string | null {
  if (error instanceof ApiError) {
    if (error.status === 409) {
      return "Возник конфликт. Обновите страницу и попробуйте снова.";
    }
    if (error.status === 422) {
      return "Проверьте введённые данные и попробуйте снова.";
    }
    return "Не удалось выполнить запрос. Попробуйте ещё раз.";
  }
  if (error instanceof DOMException) {
    if (error.name === "AbortError") return null;
    if (error.name === "TimeoutError") return "Сервер не ответил вовремя. Попробуй ещё раз.";
  }
  if (error instanceof Error) {
    return "Не удалось связаться с сервером. Проверьте подключение и попробуйте снова.";
  }
  return null;
}
