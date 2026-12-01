import { Link, Route, Routes } from "react-router";
import { SearchScreen } from "./pages/search-screen";
import { AccessModal } from "./components/access";
import { useAccess } from "./components/use-access";

function NotFound() {
  const access = useAccess();
  return (
    <>
      <main>
        <h1>Страница не найдена</h1>
      </main>
      <AccessModal access={access} />
    </>
  );
}

/** Навигация и маршруты приложения. */
export function App() {
  return (
    <>
      <nav aria-label="Основная навигация" className="mx-auto max-w-lg px-6 pt-6">
        <Link to="/">Главная</Link>
      </nav>
      <Routes>
        <Route path="/" element={<SearchScreen />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </>
  );
}
