PYTHON_API_DIR := backend
PYTHON_API_ROOT := $(abspath $(PYTHON_API_DIR))
PYTHON_API_UV := uv --directory $(PYTHON_API_DIR) run --locked
PYTHON_API_TEST := $(PYTHON_API_UV) python scripts/test.py
COUNT ?= 1
PYTHON_API_COMPOSE := docker compose -p "$(PROJECT_NAME)-python-api-$(PROJECT_TREE_ID)" -f $(PYTHON_API_ROOT)/compose.yml --project-directory $(PYTHON_API_ROOT)
PYTHON_API_HADOLINT_IMAGE := hadolint/hadolint@sha256:32dac94127fd60b7b7e3fbfc65e1383b9b5e25c9bfd7b8536de7a539fe68a12d

INSTALL_TARGETS += python-api-install
TREE_ENV_KEYS += $(PYTHON_API_DIR)/.env:POSTGRES_PORT,POSTGRES_TEST_PORT,PORT,DB_URL,TEST_DB_URL
FORMAT_TARGETS += python-api-format
LINT_TARGETS += python-api-lint python-api-check-openapi
TEST_TARGETS += python-api-test
ifneq ($(call read_answer,.copier-answers-python-api.yml,demo),)
DEMO_MIGRATION_DIRS += python-api:$(PYTHON_API_DIR)/migrations/versions
DEMO_RESET_TARGETS += python-api-reset-dev-db
endif
python-api-test_TEST_PATHS += $(PYTHON_API_DIR) contract mk/python-api.mk .copier-answers-python-api.yml
ROOT_ALLOWED += backend .copier-answers-python-api.yml contract

.PHONY: python-api-install python-api-init-env python-api-free-ports python-api-format python-api-lint python-api-test \
	python-api-test-unit python-api-db-up python-api-db-down python-api-export-openapi \
	python-api-check-openapi python-api-migrate python-api-run python-api-dockerfile-lint \
	python-api-test-db-up python-api-test-db-down python-api-test-one python-api-run-test python-api-test-db-ensure \
	python-api-prepare-test python-api-start-test

ifneq ($(FULL_CHECK_FORMATTED),1)
python-api-lint: python-api-format
endif

python-api-init-env: | copy-main-env ##Дополнить .env отсутствующими ключами и свободными портами
	$(PYTHON_API_UV) python scripts/init_env.py --project-root "$(CURDIR)" --directory "$(PYTHON_API_ROOT)"

python-api-free-ports: ## Напечатать свободные порты проекта
	@$(PYTHON_API_UV) --quiet python scripts/init_env.py --project-root "$(CURDIR)" --free-ports "$(COUNT)"

python-api-install: python-api-init-env ## Установить backend-зависимости и поднять Postgres
	uv --directory $(PYTHON_API_DIR) sync --locked --group dev
	@$(MAKE) --no-print-directory python-api-db-up

python-api-db-up: ## Поднять только dev-Postgres
	@test -f "$(PYTHON_API_DIR)/.env" || { \
		printf 'python-api-db-up: нет %s — make python-api-init-env\n' "$(PYTHON_API_DIR)/.env" >&2; \
		exit 1; \
	}
	$(PYTHON_API_COMPOSE) --env-file "$(PYTHON_API_ROOT)/.env" up -d --wait --wait-timeout 360 db

python-api-reset-dev-db:
	@bash scripts/reset_dev_db.sh "$(PROJECT_NAME)-python-api-$(PROJECT_TREE_ID)" db

python-api-db-down: ## Остановить только dev-Postgres; том сохраняется
	$(PYTHON_API_COMPOSE) --env-file "$(PYTHON_API_ROOT)/.env" rm --stop --force db

python-api-test-db-up: ## Пересоздать пустой тестовый Postgres и применить миграции
	@$(MAKE) --no-print-directory python-api-test-db-down
	@$(MAKE) --no-print-directory python-api-test-db-ensure

python-api-test-db-ensure:
	$(PYTHON_API_COMPOSE) --env-file "$(PYTHON_API_ROOT)/.env" up -d --wait --wait-timeout 360 postgres-test
	$(PYTHON_API_TEST) -m alembic upgrade head

python-api-test-db-down: ## Удалить тестовый Postgres вместе с временными данными
	$(PYTHON_API_COMPOSE) --env-file "$(PYTHON_API_ROOT)/.env" rm --stop --force postgres-test
	bash "$(CURDIR)/scripts/remove_empty_compose_network.sh" "$(PROJECT_NAME)-python-api-$(PROJECT_TREE_ID)"

python-api-format: ## Отформатировать backend
	$(PYTHON_API_UV) ruff check --fix src tests scripts
	$(PYTHON_API_UV) ruff format src tests scripts

# Шапки import повторяются по необходимости: jscpd пропускает их, тело кода остаётся в поиске.
PYTHON_API_JSCPD_IGNORE := (?m)^[ \t]*(from[ \t]+[\w.]+[ \t]+)?import[ \t]+(\([^)]*\)|[^\n]*)

python-api-lint: python-api-dockerfile-lint ## Статические проверки backend
	uv --directory $(PYTHON_API_DIR) lock --check
	$(PYTHON_API_UV) ruff check src tests scripts
	$(PYTHON_API_UV) ruff format --check src tests scripts
	$(PYTHON_API_UV) mypy src tests
	$(PYTHON_API_UV) vulture
	$(PYTHON_API_UV) lint-imports
	$(PYTHON_API_UV) deptry src
	$(PYTHON_API_UV) pylint --disable=all --enable=too-many-lines --max-module-lines=400 src migrations scripts
	$(PYTHON_API_UV) pylint --disable=all --enable=too-many-lines --max-module-lines=800 tests
	uvx jscpd==5.4.1 --format python --min-lines 10 --min-tokens 50 --threshold 0 --fail-on-empty --ignore-pattern '$(PYTHON_API_JSCPD_IGNORE)' "$(PYTHON_API_DIR)"

python-api-dockerfile-lint: ## Проверить Dockerfile backend
	docker run --rm -v "$(CURDIR)/$(PYTHON_API_DIR):/work:ro" "$(PYTHON_API_HADOLINT_IMAGE)" \
		/bin/hadolint --no-color /work/Dockerfile

python-api-test-unit: ## Unit-тесты backend без Postgres (не входит в full-check)
	$(PYTHON_API_TEST) -m pytest --no-cov tests/unit

python-api-test: ## Тесты backend с coverage на отдельной временной БД
	@set -euo pipefail; \
	trap 'status=$$?; trap - EXIT; down=0; $(MAKE) --no-print-directory python-api-test-db-down || down=$$?; if [ "$$status" -ne 0 ]; then exit "$$status"; fi; exit "$$down"' EXIT; \
	trap 'exit 130' INT; trap 'exit 143' TERM; \
	$(MAKE) --no-print-directory python-api-test-db-up; \
	$(PYTHON_API_TEST) -m alembic check; \
	$(PYTHON_API_TEST) -m pytest

python-api-test-one: ## Выбранные тесты без coverage; TEST=путь или pytest node-id
	@test -n "$(TEST)" || { printf 'задайте TEST=tests/...\n' >&2; exit 1; }
	@$(MAKE) --no-print-directory python-api-test-db-ensure
	$(PYTHON_API_TEST) -m pytest --no-cov $(TEST)

python-api-prepare-test: python-api-test-db-up ## Подготовить тестовую БД до таймера webServer

python-api-start-test: ## Запустить готовое окружение на тестовой БД, без uv sync
	@cd "$(PYTHON_API_ROOT)" && .venv/bin/python scripts/test.py scripts/run.py

python-api-run-test: python-api-prepare-test ## Сервер на тестовой БД; PORT и STATIC_DIR из окружения
	@$(MAKE) --no-print-directory python-api-start-test

python-api-migrate: ## Применить Alembic-миграции
	$(PYTHON_API_UV) alembic upgrade head

python-api-run: ## Запустить uvicorn (БД, миграции, сервер в foreground; PORT из .env)
	@set -euo pipefail; \
	$(MAKE) --no-print-directory python-api-db-up; \
	$(MAKE) --no-print-directory python-api-migrate; \
	$(PYTHON_API_UV) python scripts/run.py

python-api-export-openapi: ## Экспортировать OpenAPI в contract/openapi.json
	@mkdir -p contract
	$(PYTHON_API_UV) python -m app.export_openapi "$(CURDIR)/contract/openapi.json"

python-api-check-openapi: ## Сверить contract/openapi.json с перегенерацией
	@mkdir -p contract
	@set -euo pipefail; \
	tmp=$$(mktemp); \
	trap 'rm -f "$$tmp"' EXIT; \
	$(PYTHON_API_UV) python -m app.export_openapi "$$tmp"; \
	if ! diff -u contract/openapi.json "$$tmp"; then \
		printf 'python-api-check-openapi: contract/openapi.json устарел, выполните make python-api-export-openapi\n' >&2; \
		exit 1; \
	fi
