import { Button, Toolbar, ToolbarTitle } from "glisse";
import { useState } from "react";
import { NavLink, Route, Routes } from "react-router";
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
  const [open, setOpen] = useState(false);
  return (
    <>
      <div
        data-glisse-backdrop=""
        className="pointer-events-none fixed inset-0 -z-10 bg-gradient-to-br from-stone-100 via-slate-200 to-teal-100 dark:from-slate-950 dark:via-slate-800 dark:to-teal-950"
      />
      <header className="mx-auto max-w-5xl px-4 pt-5">
        <Toolbar
          aria-label="Шапка"
          items={[
            <ToolbarTitle key="title" title="Поставщики" subtitle="Поиск для ресторанов" />,
            "spacer",
          ]}
        />
        <nav className="flex flex-wrap items-center gap-4 py-4" aria-label="Основная навигация">
          <NavLink
            className={({ isActive }) => (isActive ? "font-bold underline" : "underline")}
            to="/"
            end
          >
            Поиск
          </NavLink>
          <NavLink
            className={({ isActive }) => (isActive ? "font-bold underline" : "underline")}
            to="/shortlist"
          >
            Шорт-лист
          </NavLink>
          <Button
            onClick={() => {
              setOpen(true);
            }}
          >
            Как это работает
          </Button>
          {access.key ? <Button onClick={access.logout}>Выйти</Button> : null}
        </nav>
      </header>
      <Routes>
        <Route path="/" element={<SearchScreen accessKey={access.key} />} />
        <Route path="/shortlist" element={<ShortlistPage accessKey={access.key} />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
      <ScoringDialog open={open} onOpenChange={setOpen} accessKey={access.key} />
      <AccessModal access={access} />
    </>
  );
}
