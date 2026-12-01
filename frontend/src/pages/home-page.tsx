import { useQuery } from "@tanstack/react-query";
import { Alert } from "../components/ui/alert";
import { Button } from "../components/ui/button";
import { getHealth } from "../services/health";

/** Главная страница: состояние бэкенда по /health. */
export function HomePage() {
  const healthQuery = useQuery({
    queryKey: ["health"],
    queryFn: ({ signal }) => getHealth(signal),
  });

  return (
    <main className="mx-auto grid max-w-lg gap-6 p-6">
      <header>
        <h1 className="text-2xl font-bold">Главная</h1>
        <p className="text-sm text-muted-foreground">
          Страницы добавляй в src/pages, маршруты — в src/app.tsx.
        </p>
      </header>
      {healthQuery.isLoading ? <p>Проверяем сервер…</p> : null}
      {healthQuery.isSuccess ? <p>Сервер: {healthQuery.data.status ?? "неизвестно"}</p> : null}
      {healthQuery.isError ? <Alert variant="destructive">Сервер недоступен.</Alert> : null}
      <Button
        type="button"
        variant="outline"
        disabled={healthQuery.isFetching}
        onClick={() => {
          void healthQuery.refetch();
        }}
      >
        Проверить снова
      </Button>
    </main>
  );
}
