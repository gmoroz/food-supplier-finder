# Frontend

React SPA проекта на Vite: страницы и компоненты, HTTP-сервисы к API бэкенда, dev-proxy на его порт. Команды — через корневой make.

Демо отключено: остаётся каркас — layout, страница 404 и главная страница с проверкой GET /health; порядок возврата демо — в `docs/development.md`. Зависимость zod оставлена для форм проекта и перечислена в списке ignoreDependencies файла `frontend/knip.json`: когда появится первая форма, убери её оттуда.

## Связи

- Цели слоя — `mk/react-spa.mk`: react-spa-init-env, react-spa-install, react-spa-format, react-spa-lint, react-spa-test, react-spa-build; агрегатные цели и порядок работы — в `docs/development.md`, инварианты проекта — в `docs/invariants.md`.
- HTTP-слой ходит в API бэкенда по /api/v1 и /health: dev-proxy Vite берёт PORT бэкенда из его .env (см. `frontend/vite.config.ts`).
- API-клиент из OpenAPI выключен (use_api_client=false): типы ответов описаны локально в сервисах. Чтобы включить, перегенерируй слой с use_api_client=true при наличии contract/openapi.json.
- Радиус разлёта: смена API бэкенда требует ручной правки типов и вызовов в `frontend/src/services/`.
- Смена пинов в шаблоне: перегенерируй слой, в `frontend/` выполни pnpm install --lockfile-only и перенеси `frontend/pnpm-lock.yaml` в шаблон.

## Где что менять

- `frontend/src/pages/` — страницы и сборка экрана.
- `frontend/src/components/` — UI без запросов к API.
- `frontend/src/services/` — HTTP и вызовы API; без JSX.
- `frontend/src/lib/` — Zod-схемы форм и чистые хелперы.

- `frontend/src/app.tsx` — маршруты React Router.
- `frontend/src/components/ui/` — shadcn-компоненты.

## Правила

- Server-state — TanStack Query; не добавляй Zustand для данных с сервера, иначе данные сервера живут в двух кэшах и после мутации показывают разное.
- HTTP — openapi-fetch и обёртка с дедлайном в `frontend/src/services/http.ts`; `frontend/src/services/health.ts` — образец вызова; axios не использовать, иначе запрос идёт мимо обёртки: без дедлайна и без типов из сгенерированного клиента.
- Формы валидируй ручными Zod-схемами в файле schemas.ts каталога `frontend/src/lib` (его создаёт первая форма); Zod из OpenAPI не генерируй, иначе форма проверяет поля по схеме API вместо правил ввода, и любая правка контракта молча меняет её поведение.

- Для file:// используется HashRouter (выбор в `frontend/src/main.tsx`).
- Тема — CSS-переменные с тёмным вариантом по системной настройке.
- Тест нового экрана размещай рядом со страницей: `frontend/src/test/render-screen.tsx` создаёт QueryClientProvider и MemoryRouter; образец — `frontend/src/pages/home-page.test.tsx`. Проверяй загрузку, данные и ошибки; пороги coverage заданы в `frontend/vitest.config.ts` и применяются к каждому файлу отдельно.
- Стили — Tailwind utility-классы, без CSS-in-JS.
- Не добавляй параметры, которые нужны только тестам; тестируй неизменяемый боевой контракт, иначе тест проверяет путь, которого нет в проде, и пропускает дефект боевого пути.

## Команды

- `make react-spa-init-env` — .env со случайным свободным портом Vite; в существующий .env без PORT дописывает его, заданный PORT не перезаписывает.
- `make react-spa-install` — init-env + зависимости.
- `make react-spa-format` / `make react-spa-lint` / `make react-spa-test`.


Хост-порт Vite — из переменной PORT окружения, а при её отсутствии из `frontend/.env` (шаблон — `frontend/.env.example`). Без PORT vite не стартует.
