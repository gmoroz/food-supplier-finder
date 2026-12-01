.DEFAULT_GOAL := help
SHELL := /usr/bin/env bash

INSTALL_TARGETS :=
FORMAT_TARGETS :=
LINT_TARGETS := check-root check-agents check-demo
TEST_TARGETS :=
DEMO_MIGRATION_DIRS :=
DEMO_RESET_TARGETS :=
ROOT_ALLOWED := .copier-answers-core.yml
# Команда-обёртка прогона test: кубик задаёт её в mk/, пусто — цели test идут напрямую.
TEST_WRAPPER :=
# make test запускает только цели, чьи пути затронуты изменениями (select_tests.sh). Цель объявляет свои
# входы в <цель>_TEST_PATHS (каталог слоя, свой mk/*.mk, lock-файлы); правка пути из TEST_COMMON_PATHS
# запускает все цели, TEST_ALL=1 - тоже. Цель без путей - ошибка, молчаливого умолчания нет.
# <цель>_TEST_EXCLUDE_PATHS - подкаталоги путей цели, чья правка её не запускает (их проверяет другая цель проекта);
# цель, которой нужен список изменённых файлов, берёт его из `bash scripts/select_tests.sh --changed`.
TEST_COMMON_PATHS := Makefile .copier-answers-core.yml scripts/check_agents.sh scripts/check_demo.sh scripts/check_root.sh \
	scripts/install_cargo_tools.sh scripts/load-aware-clock.sh scripts/load-aware-cpu-wait.json scripts/load-aware-nextest \
	scripts/load-aware-playwright.cjs scripts/load-aware-spawn.js scripts/load-aware-timeout \
	scripts/load-aware-timers.cjs scripts/load-aware-timeouts.js scripts/load-aware-vitest-runner.cjs \
	scripts/load_aware_pytest_timeout.py scripts/nextest_config.sh scripts/rust_line_width.sh \
	scripts/merge_rust_locks.awk scripts/reset_dev_db.sh scripts/remove_empty_compose_network.sh scripts/rust-lock-seeds scripts/select_tests.sh scripts/git_hook_env.sh \
	scripts/sync_rust_workspace.sh scripts/seed_cargo_target.sh scripts/copy_main_env_files.sh
# Параллельность целей внутри make test; Rust-проекты ниже ставят -j1.
TEST_JOBS :=
RUST_WORKSPACE_MEMBERS :=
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
# copy-main-env не переносит их из главного дерева, init-env кубика выдаёт worktree свободные порты,
# иначе Postgres и серверы главного дерева и linked worktree делили бы один хост-порт.
TREE_ENV_KEYS :=

# Ответы copier читаются при make, не через Jinja _external_data: copier update рендерит
# шаблон в пустой temp без answers соседей, и подставленное имя вышло бы пустым.
# Отсутствующий файл даёт пустую строку: кубик сам решает, ошибка это или нет.
read_answer = $(shell if [ -f '$(1)' ]; then sed -n 's/^$(2):[[:space:]]*//p' '$(1)' | head -n 1 | tr -d "\r\"'"; fi)
PROJECT_NAME := $(call read_answer,.copier-answers-core.yml,project_name)
# Суффикс compose-проектов и образов: main и linked worktree с одним PROJECT_NAME не делят том Postgres,
# контейнер и тег образа. Хеш пути корня стабилен между прогонами и короткий для имени docker.
PROJECT_TREE_ID := $(shell printf '%s' '$(CURDIR)' | sha256sum | cut -c1-12)

# Версии из install-целей разделяют кэш машины; PATH проекта не зависит от ~/.cargo/bin.
RUST_TOOLS_CACHE := $(if $(XDG_CACHE_HOME),$(XDG_CACHE_HOME),$(HOME)/.cache)/scaffold-cubes/cargo-tools
RUST_TOOLS_BIN := $(CURDIR)/target/cargo-tools/bin
install_cargo_tools = bash "$(CURDIR)/scripts/install_cargo_tools.sh" "$(RUST_TOOLS_CACHE)" "$(RUST_TOOLS_BIN)" $(1)
# Общий корневой cargo target Rust-кубиков; linked worktree получает его копию из главного дерева.
seed_cargo_target = bash "$(CURDIR)/scripts/seed_cargo_target.sh" target

-include mk/*.mk

ifneq ($(strip $(RUST_WORKSPACE_MEMBERS)),)
# Относительный CARGO_TARGET_DIR считается от корня проекта до перехода в каталог крейта.
RUST_TARGET_DIR := $(abspath $(if $(CARGO_TARGET_DIR),$(CARGO_TARGET_DIR),target))
export CARGO_TARGET_DIR := $(RUST_TARGET_DIR)
export PATH := $(RUST_TOOLS_BIN):$(PATH)
# .config — nextest.toml: nextest читает конфиг только из корня workspace.
ROOT_ALLOWED += Cargo.toml Cargo.lock .config
LINT_TARGETS += check-rust-workspace
# Cargo-цели Rust делят target/ и очищают его на CI, поэтому выбранные цели test идут по одной.
TEST_JOBS := -j1
endif

.PHONY: install format lint test full-check pre-commit-check pre-push-check push help configure-demo check-demo e2e-test-complete sync-rust-workspace check-rust-workspace copy-main-env \
	$(INSTALL_TARGETS) $(FORMAT_TARGETS) $(LINT_TARGETS) $(TEST_TARGETS) $(DEMO_RESET_TARGETS) $(PRE_PUSH_TARGETS) $(POST_PUSH_TARGETS)

copy-main-env:
	@bash "$(CURDIR)/scripts/copy_main_env_files.sh" $(TREE_ENV_KEYS)

# Безусловно: install-цели кубиков зовут и full-check, и setup .offload.yaml напрямую.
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

# Барьер пуст без кубика e2e; deploy-smoke ждёт завершения e2e, если он есть.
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

sync-rust-workspace:
	@bash scripts/sync_rust_workspace.sh

configure-demo: ## Включить или отключить демо во всех слоях: DEMO=true|false
	@case '$(DEMO)' in true|false) ;; *) printf 'configure-demo: укажи DEMO=true или DEMO=false\n' >&2; exit 1;; esac
	@set -euo pipefail; \
	changed=0; \
	for answers in .copier-answers-*.yml; do \
		if grep -q '^demo: ' "$$answers" && ! grep -qx 'demo: $(DEMO)' "$$answers"; then changed=1; fi; \
	done; \
	if [ "$$changed" -eq 0 ]; then printf 'configure-demo: значение уже установлено\n'; exit 0; fi; \
	source_path='$(call read_answer,.copier-answers-core.yml,_src_path)'; \
	case "$$source_path" in git+file://*) source_path="$${source_path#git+file://}";; /*) ;; *) printf 'configure-demo: _src_path должен указывать на локальный шаблон\n' >&2; exit 1;; esac; \
	CONFIGURE_DEMO=1 RESET_DEV_DB='$(RESET_DEV_DB)' DEMO_MIGRATION_DIRS='$(DEMO_MIGRATION_DIRS)' \
		$(MAKE) -C "$$source_path" update-project PROJECT="$(CURDIR)" DATA="demo=$(DEMO)"; \
	$(if $(strip $(DEMO_RESET_TARGETS)),$(MAKE) --no-print-directory $(DEMO_RESET_TARGETS),:)

check-demo:
	@bash scripts/check_demo.sh

check-root:
	@bash scripts/check_root.sh $(ROOT_ALLOWED)

check-rust-workspace:
	@bash scripts/sync_rust_workspace.sh --check

check-agents:
	@bash scripts/check_agents.sh
