import { NavLink, Route, Routes } from "react-router";
import { Button } from "./components/ui/button";
import { SearchScreen } from "./pages/search-screen";
import { ShortlistPage } from "./pages/shortlist-page";
import { AccessModal } from "./components/access";
import { useAccess } from "./components/use-access";
import { ScoringDialog } from "./components/scoring-dialog";

function NotFound() {
  return (
    <main>
      <h1>Страница не найдена</h1>
    </main>
  );
}

/** Навигация и маршруты приложения. */
export function App() {
  const access = useAccess();
  return (
    <>
      {access.key ? (
        <>
          <header className="border-b border-border bg-card">
            <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-4 px-4 py-4">
              <span className="text-xl font-semibold">Поставщики</span>
              <nav className="flex flex-wrap items-center gap-2" aria-label="Основная навигация">
                <Button
                  asChild
                  variant="ghost"
                  className="aria-[current=page]:bg-secondary aria-[current=page]:text-primary"
                >
                  <NavLink to="/" end>
                    Поиск
                  </NavLink>
                </Button>
                <Button
                  asChild
                  variant="ghost"
                  className="aria-[current=page]:bg-secondary aria-[current=page]:text-primary"
                >
                  <NavLink to="/shortlist">Шорт-лист</NavLink>
                </Button>
                <ScoringDialog accessKey={access.key} />
                <Button type="button" variant="outline" onClick={access.logout}>
                  Выйти
                </Button>
              </nav>
            </div>
          </header>
          <Routes>
            <Route path="/" element={<SearchScreen accessKey={access.key} />} />
            <Route path="/shortlist" element={<ShortlistPage accessKey={access.key} />} />
            <Route path="*" element={<NotFound />} />
          </Routes>
        </>
      ) : null}
      <AccessModal access={access} />
    </>
  );
}
