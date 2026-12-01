# Backend (python-api)

FastAPI-бэкенд проекта: HTTP API на Postgres с OpenAPI-контрактом. Пакет app — в `backend/src/app/`, команды — через корневой make.

## Связи

- Цели слоя — `mk/python-api.mk`; агрегатные цели и порядок работы — в `docs/development.md`, инварианты проекта — в `docs/invariants.md`.
- Единственный OpenAPI-контракт проекта — `contract/openapi.json`; клиентские слои и e2e читают только его, слой его экспортирует.
- e2e-слой готовит и стартует сервер через python-api-prepare-test / python-api-start-test / python-api-run-test (webServer Playwright).
- Postgres поднимается через `backend/compose.yml`: dev-сервис db с постоянным томом и тестовый postgres-test на tmpfs и отдельном порту.
- Радиус разлёта: смена схемы или маршрутов устаревает `contract/openapi.json` — иначе python-api-check-openapi в lint падает; смена ORM-модели требует миграции в `backend/migrations/`; смена пина — `backend/uv.lock`.

## Где что менять

- `backend/src/app/api/` — роуты и DI, без бизнес-логики и без прямого доступа к БД: границу проверяет import-linter (контракты в `backend/pyproject.toml`).
- `backend/src/app/services/` — бизнес-логика; возвращает Pydantic; не держит AsyncSession и не импортирует fastapi (import-linter).
- `backend/src/app/database/repositories/` — только SQLAlchemy; flush, не commit.
- `backend/src/app/database/models/` — ORM.
- `backend/src/app/schemas/` — Pydantic V2.
- `backend/migrations/` — Alembic-миграции.

Транзакция открывается только в `backend/src/app/database/session.py` (session.begin в get_session): граница транзакции одна на запрос, поэтому repositories ограничиваются flush.

## Правила

- DI: фабрики и *Dep в `backend/src/app/api/dependencies.py`.
- В файлах routes.py запрещены response_model= и голый Depends(, иначе схема ответа задаётся второй раз рядом с аннотацией возврата и расходится с ней, а зависимость в обход Annotated-алиаса из dependencies.py не подменяется в тестах через dependency_overrides.
- Файл роутов — только routes.py, не router.py, иначе правило про response_model= и Depends( для routes.py не покрывает новый файл, и поиск роутов по имени его пропускает.
- Ошибки — подклассы ServiceError из `backend/src/app/services/exceptions.py`; тело ответа {error_code, message} собирает `backend/src/app/api/error_handlers.py`.
- ItemService и ItemRepository — явные операции, без generic CRUD и хуков. Ошибка целостности классифицируется в конкретной операции, не общим перехватом всех IntegrityError: иначе общий код не знает, какая операция упала, и клиент получает неверный код ошибки.
- ItemService, ItemRepository и маршруты items — демонстрационный код; порядок отключения демо — в `docs/development.md`, вручную его не удалять.
- Константы — в `backend/src/app/const/`, enum — в `backend/src/app/enums.py`.
- Тесты: `backend/tests/unit/` без Postgres, `backend/tests/integration/` с тестовой БД.
- client из `backend/tests/fixtures/database.py` изолирует тест savepoint-транзакцией. Для гонок используй transaction_client из `backend/tests/fixtures/transactions.py`: каждый запрос проходит настоящую транзакцию, данные очищаются между тестами. В демо Item нет уникального бизнес-ограничения; не добавляй его ради теста гонки.
- После смены пинов обнови lock: uv lock в `backend/`, закоммить `backend/uv.lock` — иначе uv lock --check в lint падает.

## Команды

- make python-api-init-env — дописать отсутствующие ключи .env: PORT, POSTGRES_PORT, POSTGRES_TEST_PORT, DB_URL, TEST_DB_URL; существующие значения не меняются
- make python-api-install — init-env + зависимости + Postgres
- make python-api-run / make python-api-migrate
- make python-api-export-openapi / проверка в make lint
- make python-api-test-unit — unit без Postgres (полный гейт — make test)
- make python-api-db-up / make python-api-db-down — только dev-сервис db с постоянным томом
- make python-api-test-db-up / make python-api-test-db-down — отдельный postgres-test, данные в tmpfs
- make python-api-test — миграции и coverage на тестовой БД, удаление postgres-test при любом исходе; dev-БД не затрагивается
- make python-api-test-one TEST=tests/integration/test_transactions.py — выбранный файл или pytest node-id без coverage-порога; тестовая БД остаётся для повторного запуска
- make python-api-run-test — подготовка и сервер на тестовой БД; PORT и STATIC_DIR берутся из окружения
- make python-api-prepare-test — БД и миграции до Playwright; make python-api-start-test — готовое .venv без uv sync внутри webServer

Хост-порты только из `backend/.env` (шаблон — `backend/.env.example` без реальных портов). Compose и make python-api-run без .env падают с подсказкой вызвать init-env. Имя compose-проекта — <project_name>-python-api-<hash пути корня>: у каждого git worktree свой контейнер и том Postgres.
