# deploy

Один production-образ: выбранный бэкенд отдаёт API и собранный SPA. Каталог статики задаёт переменная STATIC_DIR.

Демо отключено: smoke проверяет `GET /health`, отдачу SPA и JSON-ответ 404 на неизвестный маршрут API. Вернуть демо — механизмом демо проекта (`docs/development.md`).

## Что где менять

- `deploy/Dockerfile` — стадия SPA и ENV STATIC_DIR.
- `deploy/compose.yml` — приложение и Postgres; volume postgres_data.
- `deploy/.env.example` — шаблон без секретов; рабочий .env не коммитить, он в `deploy/.gitignore` и содержит секреты.
- `deploy/scripts/smoke.sh` — проверки живого контейнера (curl/sh).
- `deploy/scripts/init_env.sh` — заполняет `.env` случайными секретами и хост-портами.
- `deploy/scripts/test_deploy.sh` — проверки создания .env, дедлайнов и очистки smoke; запускает `make deploy-test`.
- `mk/deploy.mk` — сборка, lint, up, down и smoke.

## Связи

- `mk/deploy.mk` читает каталоги бэкенда и SPA из `.copier-answers-react-spa.yml` и `.copier-answers-python-api.yml`, а имя проекта — из `.copier-answers-core.yml`: значения берутся при make, не через Jinja.
- `make deploy-build` собирает образ по Dockerfile бэкенда и кладёт поверх собранный SPA; при включённом API-клиенте (use_api_client=true) сперва устанавливает зависимости SPA и генерирует типы.
- `make deploy-smoke` зависит от `make python-api-test` и `make e2e-test-complete`.

## Правила

- Хост-порты только на 127.0.0.1: APP_HOST_PORT (app) и POSTGRES_HOST_PORT (Postgres) из `deploy/.env` (случайные, пишет `make deploy-init-env`), иначе приложение и Postgres открыты в локальной сети машины.
- `make deploy-down` останавливает проект и не удаляет том postgres_data. Полный снос томов: `docker compose -p <project_name>-deploy down -v --remove-orphans`, где project_name из `.copier-answers-core.yml` (то же имя проекта, что даёт make).
- `make deploy-smoke` поднимает отдельный compose-проект: Docker назначает ему свободные хост-порты с эфемерными секретами (не из боевого .env), а в конце удаляются только его контейнеры, тома и образы; боевой `deploy/.env`, тома и образы не затрагиваются. Имя smoke-проекта — `<project_name>-smoke-<hash пути корня>`, образы — `<project_name>-smoke-<hash>:local` и `<project_name>-smoke-backend-<hash>:local`: у каждого git worktree свои.
- Сборку бэкенда не дублировать в `deploy/`: её делает Dockerfile бэкенда, и вторая сборка разойдётся с первой.
- Конфигурация приложения — только через переменные окружения. Секреты в образ не записывать: иначе они остаются в его слоях.
- Новый сервис добавляется в `deploy/compose.yml`. Реверс-прокси (Caddy, nginx) рядом не ставить: бэкенд сам отдаёт API и статику, второй вход излишен.
- `deploy/.env` создаётся только через `make deploy-init-env` (случайные секреты и хост-порты), иначе в .env попадают слабые или повторяющиеся секреты и занятые хост-порты. Значения из `deploy/.env.example` пустые и не являются production secrets.
- Postgres требует Docker Engine 25+ и Compose 2.20.2+ (start_interval). Инициализация имеет 300 секунд без расхода попыток, опрос каждую секунду; после неё 5 попыток с интервалом 2 секунды и таймаутом 5 секунд. `compose up --wait-timeout 420` оставляет время и приложению; зависший стек завершается ошибкой и логами, smoke удаляет свои ресурсы.

## После правки

- После правки Dockerfile или compose.yml — `make deploy-lint`; после изменения поведения deploy или smoke — `make deploy-smoke`.
