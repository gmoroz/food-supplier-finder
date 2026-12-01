import { Link, Route, Routes } from "react-router";
import { ItemsPage } from "./pages/items-page";
import { ItemPage } from "./pages/item-page";

/** Навигация и маршруты приложения. */
export function App() {
  return (
    <>
      <nav aria-label="Основная навигация" className="mx-auto max-w-lg px-6 pt-6">
        <Link to="/">Элементы</Link>
      </nav>
      <Routes>
        <Route path="/" element={<ItemsPage />} />
        <Route path="/items/:id" element={<ItemPage />} />
        <Route
          path="*"
          element={
            <main>
              <h1>Страница не найдена</h1>
            </main>
          }
        />
      </Routes>
    </>
  );
}
