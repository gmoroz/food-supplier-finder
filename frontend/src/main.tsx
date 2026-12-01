import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, HashRouter } from "react-router";
import { App } from "./app";
import { AppBoundary } from "./components/app-boundary";
import "./index.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: 1,
    },
  },
});

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("Не найден корневой элемент приложения");
}

createRoot(rootElement).render(
  <StrictMode>
    <AppBoundary>
      <QueryClientProvider client={queryClient}>
        {window.location.protocol === "file:" ? (
          <HashRouter>
            <App />
          </HashRouter>
        ) : (
          <BrowserRouter>
            <App />
          </BrowserRouter>
        )}
      </QueryClientProvider>
    </AppBoundary>
  </StrictMode>,
);
