# Образы Docker закреплены неизменяемыми digest: ci-lint не ставит чужой runtime-язык.
CI_ACTIONLINT_IMAGE := rhysd/actionlint@sha256:9d36088643581e728c969f35141f88139fec77280b2be23c1f66f8e40e1025e7
CI_ZIZMOR_IMAGE := ghcr.io/zizmorcore/zizmor@sha256:863026d54f91271b10b60b67ad8054cb37120167e162482597db102b3026a284

LINT_TARGETS += ci-lint
ROOT_ALLOWED += .github .copier-answers-ci.yml
TEST_TARGETS += ci-test
ci-test_TEST_PATHS += .github mk/ci.mk .copier-answers-ci.yml

.PHONY: ci-lint ci-test

ci-test: ## Проверить диагностику Docker, выбор uv в workflow и правила инструкции
	@bash .github/scripts/test_ci.sh

ci-lint: ## Проверить GitHub Actions workflow: actionlint, zizmor и контракт
	@set -euo pipefail; \
	if ! command -v docker >/dev/null 2>&1; then \
		printf 'ci-lint: нужен Docker с доступным демоном — установи Docker и запусти его\n' >&2; \
		exit 1; \
	fi; \
	if ! docker info >/dev/null 2>&1; then \
		printf 'ci-lint: демон Docker недоступен — запусти Docker и проверь права доступа\n' >&2; \
		exit 1; \
	fi; \
	docker run --rm -v "$(CURDIR):/repo:ro" --workdir /repo "$(CI_ACTIONLINT_IMAGE)" -color; \
	docker run --rm -v "$(CURDIR):/repo:ro" --workdir /repo "$(CI_ZIZMOR_IMAGE)" --offline --pedantic .github/workflows/; \
	bash .github/scripts/check_workflow_contract.sh; \
	printf 'ci-lint: OK\n'
