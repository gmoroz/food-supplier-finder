#!/usr/bin/env bash
# Регрессии локального lint, установки uv и правил инструкции, без запуска GitHub Actions.
set -euo pipefail

script="$(realpath "$0")"
case "${1:-all}" in
    missing_docker)
        work="$(mktemp -d)"
        trap 'rm -rf "$work"' EXIT
        if PATH="$work" /usr/bin/make --no-print-directory -f mk/ci.mk ci-lint SHELL=/bin/bash > "$work/lint.log" 2>&1; then
            printf 'ci-test: lint без Docker прошёл\n' >&2
            exit 1
        fi
        if ! grep -Fq 'ci-lint: нужен Docker' "$work/lint.log"; then
            cat "$work/lint.log" >&2
            printf 'ci-test: нет понятной диагностики отсутствующего Docker\n' >&2
            exit 1
        fi
        ;;
    uv_install)
        step="$(sed -n '/name: Install uv/{n;p;}' .github/workflows/check.yml)"
        if [[ "$step" != *'uses: astral-sh/setup-uv@'* ]]; then
            printf 'ci-test: Install uv должен выполняться без условия\n' >&2
            exit 1
        fi
        ;;
    agents_rules)
        # Запрет каталога целиком останавливал агента перед собственным workflow проекта.
        agents=".github/AGENTS.md"
        for stale in 'Единственный workflow' '`.github/workflows/` не править'; do
            if grep -Fq -- "$stale" "$agents"; then
                printf 'ci-test: %s запрещает workflow проекта: %s\n' "$agents" "$stale" >&2
                exit 1
            fi
        done
        for rule in 'Проверки добавляй в make-цели' 'make full-check'; do
            if ! grep -Fq -- "$rule" "$agents"; then
                printf 'ci-test: в %s нет правила: %s\n' "$agents" "$rule" >&2
                exit 1
            fi
        done
        ;;
    all)
        failed=0
        for scenario in missing_docker uv_install agents_rules; do
            if bash "$script" "$scenario"; then
                printf 'ci-test: %s OK\n' "$scenario"
            else
                printf 'ci-test: %s FAIL\n' "$scenario" >&2
                failed=1
            fi
        done
        exit "$failed"
        ;;
    *) printf 'ci-test: неизвестный сценарий %s\n' "$1" >&2; exit 1 ;;
esac
