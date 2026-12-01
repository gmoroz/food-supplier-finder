import { useQuery } from "@tanstack/react-query";
import { Alert } from "../components/ui/alert";
import { Button } from "glisse";
import { getHealth } from "../services/health";

/** Главная страница: состояние бэкенда по /health. */
export function HomePage() {
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => getHealth(signal),
  });

  return (
    <div className="grid gap-3 py-4">
      {healthQuery.isLoading ? <p>Проверяем сервер…</p> : null}
      {healthQuery.isSuccess ? <p>Сервер: {healthQuery.data.status ?? "неизвестно"}</p> : null}
      {healthQuery.isError ? <Alert variant="destructive">Сервер недоступен.</Alert> : null}
      <Button
        type="button"
        disabled={healthQuery.isFetching}
        onClick={() => {
          void healthQuery.refetch();
        }}
      >
        Проверить снова
      </Button>
    </div>
  );
}
