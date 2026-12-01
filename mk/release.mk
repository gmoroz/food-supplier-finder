LINT_TARGETS += release-lint
TEST_TARGETS += release-test
release-test_TEST_PATHS += deploy/scripts/server_deploy.sh deploy/scripts/test_server_deploy.sh mk/release.mk

.PHONY: release-lint release-test

release-lint: ## Проверить shell-скрипты выкладки
	@docker run --rm -v "$(CURDIR):/work:ro" "$(DEPLOY_SHELLCHECK_IMAGE)" \
		--shell=bash /work/deploy/scripts/server_deploy.sh /work/deploy/scripts/test_server_deploy.sh

release-test: ## Проверить серверную выкладку и откат
	@bash deploy/scripts/test_server_deploy.sh
