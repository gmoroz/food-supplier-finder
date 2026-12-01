# hadolint v2.15.1. Digest индекса, не тег: тег перезаписывается.
DEPLOY_HADOLINT_IMAGE := hadolint/hadolint@sha256:32dac94127fd60b7b7e3fbfc65e1383b9b5e25c9bfd7b8536de7a539fe68a12d
# ShellCheck v0.11.0. Digest индекса, не тег: тег перезаписывается.
DEPLOY_SHELLCHECK_IMAGE := koalaman/shellcheck@sha256:61862eba1fcf09a484ebcc6feea46f1782532571a34ed51fedf90dd25f925a8d

DEPLOY_DIR := deploy
DEPLOY_BACKEND := python-api
DEPLOY_SPA_ANSWERS := .copier-answers-react-spa.yml
DEPLOY_BACKEND_ANSWERS := .copier-answers-$(DEPLOY_BACKEND).yml
DEPLOY_CORE_ANSWERS := .copier-answers-core.yml

DEPLOY_BACKEND_KEY := python_api_dir


# Эфемерные секреты только для deploy-smoke / deploy-lint; в .env.example не лежат.
SMOKE_POSTGRES_PASSWORD := smoke-pg-pass-ephemeral
SMOKE_SECRET_KEY := smoke-secret-key-ephemeral-32chars
SMOKE_ACCESS_KEY := smoke-access-key-ephemeral-32chars
DEPLOY_COMPOSE := docker compose -f "$(DEPLOY_DIR)/compose.yml" --project-directory "$(DEPLOY_DIR)"

# project_name и каталоги — из answers при make, не через Jinja
# `_external_data`. copier update рендерит old/new copy в пустой temp
# (copier/_main.py:_apply_update), поэтому `.copier-answers-core.yml` там
# отсутствует -> MissingFileWarning и пустое имя (`DEPLOY_PROJECT := -deploy`).
# !include также не сливает _external_data между questions.yml.
# read_answer и PROJECT_NAME задаёт корневой Makefile (core).
ifeq ($(strip $(PROJECT_NAME)),)
$(error deploy: пустой project_name в $(DEPLOY_CORE_ANSWERS))
endif
DEPLOY_IMAGE := $(PROJECT_NAME)-deploy-$(PROJECT_TREE_ID):local
DEPLOY_BACKEND_IMAGE := $(PROJECT_NAME)-deploy-backend-$(PROJECT_TREE_ID):local
DEPLOY_PROJECT := $(PROJECT_NAME)-deploy
SMOKE_PROJECT := $(PROJECT_NAME)-smoke-$(PROJECT_TREE_ID)
DEPLOY_BACKEND_DIR := $(call read_answer,$(DEPLOY_BACKEND_ANSWERS),$(DEPLOY_BACKEND_KEY))
DEPLOY_SPA_DIR := $(call read_answer,$(DEPLOY_SPA_ANSWERS),react_spa_dir)

LINT_TARGETS += deploy-lint
TEST_TARGETS += deploy-test deploy-smoke
deploy-test_TEST_PATHS += $(DEPLOY_DIR) mk/deploy.mk .copier-answers-deploy.yml
# Smoke собирает образ из бэкенда и SPA и поднимает их вместе.
deploy-smoke_TEST_PATHS += $(deploy-test_TEST_PATHS) $(DEPLOY_BACKEND_DIR) $(DEPLOY_SPA_DIR) contract
ROOT_ALLOWED += deploy .copier-answers-deploy.yml

.PHONY: deploy-lint deploy-build deploy-init-env deploy-up deploy-down deploy-smoke deploy-test

deploy-test: ## Проверить создание .env, дедлайны и очистку smoke
	@bash "$(DEPLOY_DIR)/scripts/test_deploy.sh" "$(DEPLOY_DIR)" "$(DEPLOY_BACKEND)"

deploy-lint: ## Проверить Dockerfile, shell-скрипты и схему Compose
	@set -euo pipefail; \
	docker run --rm -v "$(CURDIR):/work:ro" "$(DEPLOY_HADOLINT_IMAGE)" \
		/bin/hadolint --no-color \
		"/work/$(DEPLOY_DIR)/Dockerfile" \
		"/work/$(DEPLOY_BACKEND_DIR)/Dockerfile"; \
	docker run --rm -v "$(CURDIR):/work:ro" "$(DEPLOY_SHELLCHECK_IMAGE)" \
		--shell=bash "/work/$(DEPLOY_DIR)/scripts/smoke.sh" "/work/$(DEPLOY_DIR)/scripts/test_deploy.sh" "/work/$(DEPLOY_DIR)/scripts/init_env.sh"; \
	lint_env=$$(mktemp); \
	trap 'rm -f "$$lint_env"' EXIT; \
	grep -vE '^(APP_HOST_PORT|POSTGRES_HOST_PORT|POSTGRES_PASSWORD|SECRET_KEY|DB_URL|DATABASE_URL|YANDEX_SEARCH_API_KEY|YANDEX_FOLDER_ID|LLM_BASE_URL|LLM_API_KEY|LLM_MODEL|ACCESS_KEYS|MAX_SEARCHES_PER_DAY)=' \
		"$(DEPLOY_DIR)/.env.example" > "$$lint_env"; \
	printf 'POSTGRES_PASSWORD=%s\n' "$(SMOKE_POSTGRES_PASSWORD)" >> "$$lint_env"; \
	printf 'SECRET_KEY=%s\n' "$(SMOKE_SECRET_KEY)" >> "$$lint_env"; \
	printf 'DB_URL=postgresql://app:%s@postgres:5432/app\n' "$(SMOKE_POSTGRES_PASSWORD)" >> "$$lint_env"; \
	printf 'YANDEX_SEARCH_API_KEY=smoke-yandex-key\nYANDEX_FOLDER_ID=smoke-folder\nLLM_BASE_URL=https://openrouter.ai/api/v1\nLLM_API_KEY=smoke-llm-key\nLLM_MODEL=smoke-model\nACCESS_KEYS=["%s"]\nMAX_SEARCHES_PER_DAY=50\n' "$(SMOKE_ACCESS_KEY)" >> "$$lint_env"; \
	printf 'APP_HOST_PORT=20000\nPOSTGRES_HOST_PORT=20001\n' >> "$$lint_env"; \
	DEPLOY_IMAGE="$(DEPLOY_IMAGE)" COMPOSE_ENV_FILE="$$lint_env" \
		$(DEPLOY_COMPOSE) -p "$(DEPLOY_PROJECT)-lint" --env-file "$$lint_env" config -q

ifeq ($(call read_answer,$(DEPLOY_SPA_ANSWERS),use_api_client),true)
deploy-build: react-spa-install
endif
# Без демо у rust-api нет SQL-запросов и каталога .sqlx: Dockerfile бэкенда копирует его всегда, поэтому в контекст кладётся пустой.
deploy-build: ## Собрать образ бэкенда и положить поверх него SPA
	@set -euo pipefail; \
	if [ -z "$(DEPLOY_BACKEND_DIR)" ] || [ -z "$(DEPLOY_SPA_DIR)" ]; then \
		printf 'deploy-build: не найден каталог бэкенда (%s) или SPA (%s)\n' \
			"$(DEPLOY_BACKEND_ANSWERS)" "$(DEPLOY_SPA_ANSWERS)" >&2; \
		exit 1; \
	fi; \
	if [ "$(DEPLOY_BACKEND)" = rust-api ]; then \
		context_dir="$$(mktemp -d)"; \
		trap 'rm -rf "$$context_dir"' EXIT; \
		mkdir -p "$$context_dir/workspace"; \
		cp Cargo.lock "$$context_dir/workspace/Cargo.lock"; \
		while IFS= read -r manifest; do \
			mkdir -p "$$context_dir/workspace/$$(dirname "$$manifest")"; \
			cp "$$manifest" "$$context_dir/workspace/$$manifest"; \
		done < <(find . -path './target' -prune -o -name Cargo.toml -print); \
		cp -a "$(DEPLOY_BACKEND_DIR)/src" "$$context_dir/src"; \
		cp -a "$(DEPLOY_BACKEND_DIR)/migrations" "$$context_dir/migrations"; \
		if [ -d "$(DEPLOY_BACKEND_DIR)/.sqlx" ]; then cp -a "$(DEPLOY_BACKEND_DIR)/.sqlx" "$$context_dir/.sqlx"; else mkdir "$$context_dir/.sqlx"; fi; \
		docker build -f "$(CURDIR)/$(DEPLOY_BACKEND_DIR)/Dockerfile" \
			--build-arg "RUST_API_DIR=$(DEPLOY_BACKEND_DIR)" \
			--build-arg "RUST_WORKSPACE_MEMBERS=$(RUST_WORKSPACE_MEMBERS)" \
			-t "$(DEPLOY_BACKEND_IMAGE)" "$$context_dir"; \
	else \
		docker build -f "$(DEPLOY_BACKEND_DIR)/Dockerfile" -t "$(DEPLOY_BACKEND_IMAGE)" "$(DEPLOY_BACKEND_DIR)"; \
	fi; \
	docker build -f "$(DEPLOY_DIR)/Dockerfile" \
		--build-arg "BACKEND_IMAGE=$(DEPLOY_BACKEND_IMAGE)" \
		-t "$(DEPLOY_IMAGE)" "$(DEPLOY_SPA_DIR)"

deploy-init-env: ## Дополнить .env отсутствующими ключами, случайными секретами и хост-портами
	@bash "$(DEPLOY_DIR)/scripts/init_env.sh" "$(DEPLOY_DIR)" "$(DEPLOY_BACKEND)"

deploy-up: ## Поднять приложение и Postgres и дождаться healthcheck
	@if [ ! -f "$(DEPLOY_DIR)/.env" ]; then \
		printf 'deploy-up: нет %s — сначала make deploy-init-env\n' "$(DEPLOY_DIR)/.env" >&2; \
		exit 1; \
	fi
	@$(MAKE) --no-print-directory deploy-build
	@DEPLOY_IMAGE="$(DEPLOY_IMAGE)" $(DEPLOY_COMPOSE) -p "$(DEPLOY_PROJECT)" --env-file "$(DEPLOY_DIR)/.env" up --wait --wait-timeout 420

deploy-down: ## Остановить compose; том postgres_data сохраняется
	@DEPLOY_IMAGE="$(DEPLOY_IMAGE)" $(DEPLOY_COMPOSE) -p "$(DEPLOY_PROJECT)" down --remove-orphans --timeout 10

deploy-smoke: override DEPLOY_IMAGE := $(PROJECT_NAME)-smoke-$(PROJECT_TREE_ID):local
deploy-smoke: override DEPLOY_BACKEND_IMAGE := $(PROJECT_NAME)-smoke-backend-$(PROJECT_TREE_ID):local
deploy-smoke: $(DEPLOY_BACKEND)-test e2e-test-complete ## Собрать образ, поднять изолированный smoke-compose и проверить API и SPA
	@set -euo pipefail; \
	smoke_env=$$(mktemp); \
	smoke_started=0; \
	build_complete=0; \
	remove_smoke_image() { \
		local image="$$1"; \
		if [ "$$build_complete" -eq 0 ] && ! docker image inspect "$$image" >/dev/null 2>&1; then return 0; fi; \
		if ! docker image rm "$$image" >/dev/null; then \
			printf 'deploy-smoke: не удалось удалить образ %s\n' "$$image" >&2; \
			return 1; \
		fi; \
	}; \
	cleanup() { \
		status=$$?; \
		trap - EXIT; \
		if [ "$$status" -ne 0 ] && [ "$$smoke_started" -eq 1 ]; then \
			DEPLOY_IMAGE="$(DEPLOY_IMAGE)" COMPOSE_ENV_FILE="$$smoke_env" $(DEPLOY_COMPOSE) -p "$(SMOKE_PROJECT)" --env-file "$$smoke_env" logs >&2 || printf 'deploy-smoke: не удалось прочитать логи контейнеров\n' >&2; \
		fi; \
		down_status=0; \
		if [ "$$smoke_started" -eq 1 ]; then \
			DEPLOY_IMAGE="$(DEPLOY_IMAGE)" COMPOSE_ENV_FILE="$$smoke_env" $(DEPLOY_COMPOSE) -p "$(SMOKE_PROJECT)" --env-file "$$smoke_env" down -v --remove-orphans --timeout 10 || down_status=$$?; \
		fi; \
		if [ "$$down_status" -ne 0 ]; then \
			printf 'deploy-smoke: ошибка очистки (код %s)\n' "$$down_status" >&2; \
			if [ "$$status" -eq 0 ]; then status=$$down_status; fi; \
		fi; \
		image_status=0; \
		remove_smoke_image "$(DEPLOY_IMAGE)" || image_status=$$?; \
		remove_smoke_image "$(DEPLOY_BACKEND_IMAGE)" || image_status=$$?; \
		if [ "$$image_status" -ne 0 ] && [ "$$status" -eq 0 ]; then status=$$image_status; fi; \
		if ! rm -f "$$smoke_env"; then \
			printf 'deploy-smoke: не удалось удалить временный env-файл\n' >&2; \
			if [ "$$status" -eq 0 ]; then status=1; fi; \
		fi; \
		exit "$$status"; \
	}; \
	trap cleanup EXIT; \
	$(MAKE) --no-print-directory deploy-build "DEPLOY_IMAGE=$(DEPLOY_IMAGE)" "DEPLOY_BACKEND_IMAGE=$(DEPLOY_BACKEND_IMAGE)"; \
	build_complete=1; \
	grep -vE '^(APP_HOST_PORT|POSTGRES_HOST_PORT|POSTGRES_PASSWORD|SECRET_KEY|DB_URL|DATABASE_URL|YANDEX_SEARCH_API_KEY|YANDEX_FOLDER_ID|LLM_BASE_URL|LLM_API_KEY|LLM_MODEL|ACCESS_KEYS|MAX_SEARCHES_PER_DAY)=' \
		"$(DEPLOY_DIR)/.env.example" > "$$smoke_env"; \
	printf 'POSTGRES_PASSWORD=%s\n' "$(SMOKE_POSTGRES_PASSWORD)" >> "$$smoke_env"; \
	printf 'SECRET_KEY=%s\n' "$(SMOKE_SECRET_KEY)" >> "$$smoke_env"; \
	printf 'DB_URL=postgresql://app:%s@postgres:5432/app\n' "$(SMOKE_POSTGRES_PASSWORD)" >> "$$smoke_env"; \
	printf 'YANDEX_SEARCH_API_KEY=smoke-yandex-key\nYANDEX_FOLDER_ID=smoke-folder\nLLM_BASE_URL=https://openrouter.ai/api/v1\nLLM_API_KEY=smoke-llm-key\nLLM_MODEL=smoke-model\nACCESS_KEYS=["%s"]\nMAX_SEARCHES_PER_DAY=50\n' "$(SMOKE_ACCESS_KEY)" >> "$$smoke_env"; \
	printf 'APP_HOST_PORT=0\nPOSTGRES_HOST_PORT=0\n' >> "$$smoke_env"; \
	smoke_started=1; \
	DEPLOY_IMAGE="$(DEPLOY_IMAGE)" COMPOSE_ENV_FILE="$$smoke_env" $(DEPLOY_COMPOSE) -p "$(SMOKE_PROJECT)" --env-file "$$smoke_env" up --wait --wait-timeout 420; \
	smoke_app="$$(DEPLOY_IMAGE="$(DEPLOY_IMAGE)" COMPOSE_ENV_FILE="$$smoke_env" $(DEPLOY_COMPOSE) -p "$(SMOKE_PROJECT)" --env-file "$$smoke_env" port app 8000)"; \
	smoke_app="$${smoke_app##*:}"; \
	APP_HOST_PORT="$$smoke_app" bash "$(DEPLOY_DIR)/scripts/smoke.sh"
