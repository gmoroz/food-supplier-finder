INSTALL_TARGETS += react-spa-install
FORMAT_TARGETS += react-spa-format
LINT_TARGETS += react-spa-lint react-spa-check-generated
TEST_TARGETS += react-spa-test
ROOT_ALLOWED += frontend
react-spa-test_TEST_PATHS += frontend mk/react-spa.mk


REACT_SPA_DIR := frontend

ifneq ($(FULL_CHECK_FORMATTED),1)
react-spa-lint: react-spa-format
endif

.PHONY: react-spa-install react-spa-init-env react-spa-format react-spa-lint react-spa-test react-spa-build react-spa-generate react-spa-check-generated

react-spa-init-env: | copy-main-env ##Создать .env со случайным свободным портом Vite
	@flock -x "$(ENV_ROOT)" node "$(REACT_SPA_DIR)/scripts/init-env.mjs" "$(ENV_ROOT)" "$(ENV_ROOT)/.env" "$(ENV_ROOT)/.env.example"

react-spa-install: react-spa-init-env ## Установить зависимости frontend
	@cd $(REACT_SPA_DIR) && pnpm install --frozen-lockfile


react-spa-format: ## Отформатировать frontend
	@cd $(REACT_SPA_DIR) && pnpm format

react-spa-generate: ## Сгенерировать типы API из contract/openapi.json
	@cd $(REACT_SPA_DIR) && pnpm exec openapi-typescript ../contract/openapi.json -o src/generated/openapi.ts

react-spa-check-generated: ## Сверить сгенерированные типы API с contract/openapi.json
	@set -euo pipefail; \
	tmp=$$(mktemp --suffix=.ts); \
	trap 'rm -f "$$tmp"' EXIT; \
	cd $(REACT_SPA_DIR); \
	pnpm exec openapi-typescript ../contract/openapi.json -o "$$tmp" >/dev/null; \
	if ! diff -u src/generated/openapi.ts "$$tmp"; then \
		printf 'react-spa-check-generated: src/generated/openapi.ts устарел, выполните make react-spa-generate\n' >&2; \
		exit 1; \
	fi

react-spa-lint: ## Проверить frontend (eslint, prettier, tsc, knip)
	@cd $(REACT_SPA_DIR) && pnpm lint

react-spa-test: ## Запустить тесты frontend с coverage и vite build
	@cd $(REACT_SPA_DIR) && pnpm test
	@cd $(REACT_SPA_DIR) && pnpm exec vite build

react-spa-build: ## Собрать production-бандл SPA в dist/
	@cd $(REACT_SPA_DIR) && pnpm run build

