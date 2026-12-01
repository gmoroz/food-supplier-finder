INSTALL_TARGETS += react-spa-install
TREE_ENV_KEYS += frontend/.env:PORT
FORMAT_TARGETS += react-spa-format
LINT_TARGETS += react-spa-lint
TEST_TARGETS += react-spa-test
ROOT_ALLOWED += frontend .copier-answers-react-spa.yml
react-spa-test_TEST_PATHS += frontend mk/react-spa.mk .copier-answers-react-spa.yml


REACT_SPA_DIR := frontend

ifneq ($(FULL_CHECK_FORMATTED),1)
react-spa-lint: react-spa-format
endif

.PHONY: react-spa-install react-spa-init-env react-spa-format react-spa-lint react-spa-test react-spa-build

react-spa-init-env: | copy-main-env ##Создать .env со случайным свободным портом Vite
	@node "$(REACT_SPA_DIR)/scripts/init-env.mjs" "$(CURDIR)" "$(REACT_SPA_DIR)/.env" "$(REACT_SPA_DIR)/.env.example"

react-spa-install: react-spa-init-env ## Установить зависимости frontend
	@cd $(REACT_SPA_DIR) && pnpm install --frozen-lockfile


react-spa-format: ## Отформатировать frontend
	@cd $(REACT_SPA_DIR) && pnpm format

react-spa-lint: ## Проверить frontend (eslint, prettier, tsc, knip)
	@cd $(REACT_SPA_DIR) && pnpm lint

react-spa-test: ## Запустить тесты frontend с coverage и vite build
	@cd $(REACT_SPA_DIR) && pnpm test
	@cd $(REACT_SPA_DIR) && pnpm exec vite build

react-spa-build: ## Собрать production-бандл SPA в dist/
	@cd $(REACT_SPA_DIR) && pnpm run build

