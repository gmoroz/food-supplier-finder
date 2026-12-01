import { Link, Route, Routes } from "react-router";
import { HomePage } from "./pages/home-page";

/** Навигация и маршруты приложения. */
export function App() {
  return (
    <>
      <nav aria-label="Основная навигация" className="mx-auto max-w-lg px-6 pt-6">
        <Link to="/">Главная</Link>
      </nav>
      <Routes>
        <Route path="/" element={<HomePage />} />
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
