#!/usr/bin/env bash
# Регрессии локального lint, выбора uv по answers и правил инструкции, без запуска GitHub Actions.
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
    uv_answers)
        condition="$(sed -n '/name: Install uv/{n;s/^[[:space:]]*if: //;p;}' .github/workflows/check.yml)"
        if [[ "$condition" != "hashFiles("*" != ''" ]]; then
            printf 'ci-test: условие uv должно выбирать answers через hashFiles: %s\n' "$condition" >&2
            exit 1
        fi
        patterns="${condition#hashFiles(}"
        patterns="${patterns%) != \'\'}"
        patterns="${patterns//\'/}"
        patterns="${patterns//,/ }"
        read -r -a uv_patterns <<< "$patterns"
        for answer in .copier-answers-python-api.yml .copier-answers-python-cli.yml .copier-answers-python-cli-two.yml .copier-answers-pyo3-ext.yml .copier-answers-pyo3-ext-two.yml .copier-answers-godot-rust.yml .copier-answers-godot-rust-two.yml; do
            matched=0
            for pattern in "${uv_patterns[@]}"; do
                # Glob из настоящего workflow применяется к именам answers, включая экземпляры.
                # shellcheck disable=SC2053
                if [[ "$answer" == $pattern ]]; then matched=1; fi
            done
            if [ "$matched" -ne 1 ]; then
                printf 'ci-test: workflow не устанавливает uv для %s\n' "$answer" >&2
                exit 1
            fi
        done
        for unrelated in pyproject.toml nested/pyproject.toml .copier-answers-rust-api.yml .copier-answers-react-spa.yml; do
            for pattern in "${uv_patterns[@]}"; do
                # Glob-семантика hashFiles, а не буквальное сравнение.
                # shellcheck disable=SC2053
                if [[ "$unrelated" == $pattern ]]; then
                    printf 'ci-test: workflow выбирает uv по постороннему файлу %s\n' "$unrelated" >&2
                    exit 1
                fi
            done
        done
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
        for rule in '`.github/workflows/check.yml` не править' 'Свой workflow проект кладёт рядом новым файлом'; do
            if ! grep -Fq -- "$rule" "$agents"; then
                printf 'ci-test: в %s нет правила: %s\n' "$agents" "$rule" >&2
                exit 1
            fi
        done
        ;;
    all)
        failed=0
        for scenario in missing_docker uv_answers agents_rules; do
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
