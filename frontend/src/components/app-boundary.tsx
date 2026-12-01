import type { ReactNode } from "react";
import { ErrorBoundary } from "react-error-boundary";
import { Alert } from "./ui/alert";

/** Показывает понятное сообщение при ошибке рендеринга приложения. */
export function AppBoundary({ children }: { children: ReactNode }) {
  return (
    <ErrorBoundary
      onError={(error) => {
        console.error("Ошибка отображения страницы", error);
      }}
      fallback={
        <main className="mx-auto max-w-lg p-6">
          <Alert variant="destructive">
            Не удалось показать страницу. Обновите её и попробуйте снова.
          </Alert>
        </main>
      }
    >
      {children}
    </ErrorBoundary>
  );
}
