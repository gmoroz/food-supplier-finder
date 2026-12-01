import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useParams, useNavigate } from "react-router";
import { Alert } from "../components/ui/alert";
import { Button } from "../components/ui/button";
import { ApiError } from "../services/http";
import { deleteItem, getItem } from "../services/items";

/** Страница элемента по идентификатору из маршрута. */
export function ItemPage() {
  const { id } = useParams();
  const itemId = Number(id);
  const valid = Number.isSafeInteger(itemId) && itemId > 0;
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const query = useQuery({
    queryKey: ["item", itemId],
    queryFn: ({ signal }) => getItem(itemId, signal),
    enabled: valid,
  });
  const deleteMutation = useMutation({
    mutationFn: () => deleteItem(itemId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["items"] });
      void navigate("/");
    },
  });
  return (
    <main className="mx-auto grid max-w-lg gap-4 p-6">
      {!valid ? <h1>Некорректный идентификатор</h1> : null}
      {valid && query.isLoading ? <p>Загрузка…</p> : null}
      {query.isError ? <p role="alert">Не удалось загрузить элемент. Попробуйте ещё раз.</p> : null}
      {query.data ? (
        <>
          <h1>{query.data.title}</h1>
          <p>{query.data.description}</p>
          <Button
            type="button"
            variant="destructive"
            disabled={deleteMutation.isPending}
            onClick={() => {
              deleteMutation.mutate();
            }}
          >
            {deleteMutation.isPending ? "Удаляем…" : "Удалить"}
          </Button>
          {deleteMutation.error ? (
            <Alert variant="destructive">{getDeleteErrorMessage(deleteMutation.error)}</Alert>
          ) : null}
        </>
      ) : null}
    </main>
  );
}

function getDeleteErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.status === 404
      ? "Элемент уже удалён или не найден. Вернитесь к списку."
      : "Не удалось удалить элемент. Попробуйте ещё раз.";
  }
  if (error instanceof DOMException && error.name === "TimeoutError") {
    return "Сервер не ответил вовремя. Попробуйте ещё раз.";
  }
  if (error instanceof Error) {
    return "Не удалось удалить элемент. Проверьте подключение и попробуйте ещё раз.";
  }
  return "Не удалось удалить элемент. Попробуйте ещё раз.";
}
