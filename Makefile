.DEFAULT_GOAL := help
SHELL := /usr/bin/env bash

INSTALL_TARGETS :=
FORMAT_TARGETS :=
LINT_TARGETS := check-root check-agents
TEST_TARGETS :=
ROOT_ALLOWED := .env.example
TEST_WRAPPER :=
# make test запускает только цели, чьи пути затронуты изменениями (select_tests.sh). Цель объявляет свои
# входы в <цель>_TEST_PATHS (каталог слоя, свой mk/*.mk, lock-файлы); правка пути из TEST_COMMON_PATHS
# запускает все цели, TEST_ALL=1 - тоже. Цель без путей - ошибка, молчаливого умолчания нет.
# <цель>_TEST_EXCLUDE_PATHS - подкаталоги путей цели, чья правка её не запускает (их проверяет другая цель проекта);
# цель, которой нужен список изменённых файлов, берёт его из `bash scripts/select_tests.sh --changed`.
TEST_COMMON_PATHS := Makefile scripts/check_agents.sh scripts/check_root.sh \
	scripts/load-aware-clock.sh scripts/load-aware-cpu-wait.json scripts/load-aware-spawn.js scripts/load-aware-timeout \
	scripts/load-aware-timers.cjs scripts/load-aware-timeouts.js scripts/load-aware-vitest-runner.cjs \
	scripts/load_aware_pytest_timeout.py scripts/remove_empty_compose_network.sh scripts/select_tests.sh scripts/git_hook_env.sh \
	scripts/copy_main_env_files.sh
TEST_JOBS :=
# Проверки отправки: pre-push-хук зовёт их через make pre-push-check, отправляемые ссылки — строки
# stdin хука в PROJECT_PUSH_REFS, remote — в PROJECT_PUSH_REMOTE; make push помечает свой push PROJECT_MAKE_PUSH=1.
PRE_PUSH_TARGETS :=
# Шаги после успешного git push в make push: голый git push их не выполняет.
POST_PUSH_TARGETS :=
# Личные артефакты инструментов агента: локальный info/exclude, не трекаемый .gitignore.
# Шаблоны без ведущего /: проект может лежать в подкаталоге чужого репозитория.
# *.review/ — состояние ревью markdown-файла в Hive рядом с файлом: каталог живёт, пока идёт ревью,
# иначе make push падает на нечистом дереве.
LOCAL_TOOL_EXCLUDES := .serena/ .playwright-mcp/ *.review/
# Ключи .env со своим значением у каждого дерева (хост-порты и DSN на них): <путь .env>:<KEY,KEY>.
# copy-main-env не переносит их из главного дерева, init-env слоя выдаёт worktree свободные порты,
# иначе Postgres и серверы главного дерева и linked worktree делили бы один хост-порт.
TREE_ENV_KEYS :=

PROJECT_NAME := food-supplier-finder
# Суффикс compose-проектов и образов: main и linked worktree с одним PROJECT_NAME не делят том Postgres,
# контейнер и тег образа. Хеш пути корня стабилен между прогонами и короткий для имени docker.
PROJECT_TREE_ID := $(shell printf '%s' '$(CURDIR)' | sha256sum | cut -c1-12)

-include mk/*.mk

.PHONY: install format lint test full-check pre-commit-check pre-push-check push help e2e-test-complete copy-main-env \
	$(INSTALL_TARGETS) $(FORMAT_TARGETS) $(LINT_TARGETS) $(TEST_TARGETS) $(PRE_PUSH_TARGETS) $(POST_PUSH_TARGETS)

copy-main-env:
	@bash "$(CURDIR)/scripts/copy_main_env_files.sh" $(TREE_ENV_KEYS)

# Безусловно: install-цели слоёв зовут и full-check, и setup .offload.yaml напрямую.
$(INSTALL_TARGETS): | copy-main-env

help: ## Показать доступные команды
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; !seen[$$1]++ {printf "  %-16s %s\n", $$1, $$2}'

install: copy-main-env $(INSTALL_TARGETS) ## Подключить git hooks и локальные exclude инструментов
	@# Запись только при другом значении: в серверном зеркале rr .git только для чтения, а full-check зовёт install.
	@[ "$$(git config --get core.hooksPath)" = .githooks ] || git config core.hooksPath .githooks
	@# Без ключа rr кладёт .env главного дерева в серверное зеркало worktree, и copy-main-env не убирает из него хост-порты главного дерева.
	@[ "$$(git config --get rr.worktreeEnvFromMain)" = false ] || git config rr.worktreeEnvFromMain false
	@# noglob: шаблон *.review/ иначе раскрылся бы в каталоги ревью корня вместо записи как есть.
	@set -euo pipefail -o noglob; \
	exclude_file="$$(git rev-parse --git-path info/exclude)"; \
	mkdir -p "$$(dirname "$$exclude_file")"; \
	touch "$$exclude_file"; \
	if [ -s "$$exclude_file" ] && [ -n "$$(tail -c 1 "$$exclude_file")" ]; then printf '\n' >> "$$exclude_file"; fi; \
	for pattern in $(LOCAL_TOOL_EXCLUDES); do \
		grep -qxF "$$pattern" "$$exclude_file" || printf '%s\n' "$$pattern" >> "$$exclude_file"; \
	done
	@printf 'Git hooks подключены, локальные exclude инструментов обновлены.\n'

ifneq ($(filter install,$(MAKECMDGOALS)),)
ifneq ($(strip $(FORMAT_TARGETS)),)
$(FORMAT_TARGETS): | install
endif
endif
format: $(FORMAT_TARGETS) ## Отформатировать код

lint: format ## Отформатировать код и выполнить быстрые проверки
	@$(MAKE) --no-print-directory FULL_CHECK_FORMATTED=1 $(LINT_TARGETS)

ifeq ($(strip $(TEST_WRAPPER)),)
# Выбор в рецепте, не при разборе Makefile: отчёт и ошибка объявления путей видны только у make test.
test: ## Выполнить тесты целей с изменённым кодом (TEST_ALL=1 - все цели)
	@selected="$$(bash scripts/select_tests.sh '$(TEST_COMMON_PATHS)' $(foreach target,$(TEST_TARGETS),'$(target)=$($(target)_TEST_PATHS)' $(if $(strip $($(target)_TEST_EXCLUDE_PATHS)),'!$(target)=$($(target)_TEST_EXCLUDE_PATHS)')))" || exit 1; \
	if [ -n "$$selected" ]; then $(MAKE) --no-print-directory $(TEST_JOBS) $$selected; fi
else
# TEST_WRAPPER= в командной строке перекрывает присваивание из mk/: вложенный make идёт без обёртки.
test: ## Выполнить тесты
	@$(TEST_WRAPPER) $(MAKE) --no-print-directory TEST_WRAPPER= test
endif

# Барьер для завершения e2e перед deploy-smoke.
e2e-test-complete:

pre-commit-check: format ## Отформатировать и проверить все цели без тестов
	@$(MAKE) --no-print-directory FULL_CHECK_FORMATTED=1 $(LINT_TARGETS)

# install - пререквизит: игнорируемые зависимости (node_modules, инструменты cargo) не едут в серверное
# дерево rr, поэтому full-check ставит их сам, а не ждёт предварительного make install.
full-check: install ## Установить зависимости, последовательно выполнить lint, test и сохранить проверенный SHA
	@$(MAKE) --no-print-directory lint
	@$(MAKE) --no-print-directory test
	@# Маркер только для чистого дерева: иначе проверенный код не совпадает с коммитом, который уйдёт в push.
	@if [ -n "$$(git status --porcelain)" ]; then \
		printf 'full-check: OK (дерево не чистое, маркер для push не записан)\n'; \
	else \
		git rev-parse HEAD > "$$(git rev-parse --git-dir)/full-check-ok"; \
		printf 'full-check: OK\n'; \
	fi

push: ## Проверить чистоту, при необходимости выполнить full-check и отправить текущую ветку
	@if [ -n "$$(git status --porcelain)" ]; then printf 'push: рабочее дерево не чистое.\n' >&2; exit 1; fi
	@marker="$$(git rev-parse --git-dir)/full-check-ok"; \
	if [ -f "$$marker" ] && [ "$$(< "$$marker")" = "$$(git rev-parse HEAD)" ]; then \
		printf 'push: full-check уже выполнен для HEAD.\n'; \
	elif command -v rr >/dev/null 2>&1; then \
		rr run --agent 'make full-check' || exit $$?; \
		if [ -n "$$(git status --porcelain)" ]; then printf 'push: full-check на сервере изменил дерево; закоммить правку и повтори make push.\n' >&2; exit 1; fi; \
		git rev-parse HEAD > "$$marker"; \
	else \
		$(MAKE) --no-print-directory full-check; \
	fi
	@# remote всегда origin; другой remote -> параметр, когда появится второй.
	@PROJECT_MAKE_PUSH=1 git push --set-upstream origin HEAD
	@$(if $(strip $(POST_PUSH_TARGETS)),$(MAKE) --no-print-directory $(POST_PUSH_TARGETS),:)

pre-push-check: $(PRE_PUSH_TARGETS)
	@:

check-root:
	@bash scripts/check_root.sh $(ROOT_ALLOWED)

check-agents:
	@bash scripts/check_agents.sh
